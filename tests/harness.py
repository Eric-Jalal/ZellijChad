"""Shared by the end-to-end tests: a real zellij client in a pty, in a throwaway session.

    c = Client(config, "zc-test", cols=200, rows=40)
    c.pump(6)                 # let zellij draw
    c.key(b"\\x10")            # Ctrl p
    c.rows()                  # the screen as text, one string per row (needs pyte)
    c.text()                  # everything drawn since the last mark, escape codes removed
    c.png("shot.png")         # the screen as an image (needs pyte and pillow)
    c.close()

pyte and pillow are optional: without pyte, rows() falls back to the raw text of the last
redraw; png() needs both (pip install pyte pillow).
"""
import fcntl, importlib.machinery, importlib.util, os, pty, re, resource, select, struct
import subprocess, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
ZC_PATH = os.path.join(HERE, "..", "bin", "zchad")


def load_zc():
    loader = importlib.machinery.SourceFileLoader("zc", ZC_PATH)
    spec = importlib.util.spec_from_loader("zc", loader)
    zc = importlib.util.module_from_spec(spec)
    loader.exec_module(zc)
    return zc


def quiet_options():
    """Config lines that keep zellij's first-run screens out of a test session's way."""
    lines = ["show_release_notes false", "show_startup_tips false"]
    out = subprocess.run(["zellij", "--version"], capture_output=True, text=True).stdout.split()
    version = tuple(int(x) for x in re.findall(r"\d+", out[-1])[:3]) if out else (0, 0, 0)
    if version >= (0, 46, 0):
        # the desktop setup screen and the session card are floating panes that take the focus
        lines += ["show_setup_screen false", 'attention {', '    startup_card "never"', '}']
    return "\n".join(lines) + "\n"


# zellij 0.46 asks the terminal things pyte does not know: kitty graphics (APC), a DCS string,
# the kitty keyboard flags (CSI > u), private status reports (CSI ? n). pyte would print the
# strings as text and fail on the rest, so they are taken out before it sees them.
QUERIES = re.compile(rb"\x1b[_P][^\x1b]*\x1b\\|\x1b\[[<=>][0-9;]*[A-Za-z]|\x1b\[\?[0-9;]*n")


def clean_env(extra=None):
    """The environment without the zellij session the tests may be run from; `extra` on top.
    ZELLIJ_CLAUDE_STATE and friends stay (they give the session its own zchad, see own()), and so
    does ZELLIJ_SOCKET_DIR: it keeps the tests' sessions apart from others (a second zellij
    version, for one)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ZELLIJ")
           or k.startswith("ZELLIJ_CLAUDE_") or k == "ZELLIJ_SOCKET_DIR"}
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    env.update(extra or {})
    return env


def reap(pid, fd, secs=5):
    """Kills a client and waits for it, reading what it still writes meanwhile: a zellij 0.46
    client killed while its terminal is full cannot finish exiting until someone reads it."""
    try:
        os.kill(pid, 9)
    except OSError:
        return
    end = time.time() + secs
    while time.time() < end:
        try:
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return
        except ChildProcessError:
            return
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            try:
                os.read(fd, 65536)
            except OSError:
                time.sleep(0.05)


def claim(name, env):
    """With its own zchad (ZELLIJ_CLAUDE_STATE in env) a test session says so beside zellij's
    session files, and the real watcher leaves it alone."""
    if env.get("ZELLIJ_CLAUDE_STATE"):
        owner = load_zc().owner_path(name)
        os.makedirs(os.path.dirname(owner), exist_ok=True)
        with open(owner, "w") as f:
            f.write(env["ZELLIJ_CLAUDE_STATE"])


class Client:
    def __init__(self, config, name, cols=200, rows=40, cwd=None, env=None, layout=None):
        self.config, self.name, self.cols, self.nrows = os.path.abspath(config), name, cols, rows
        self.env = clean_env(env)
        self.out = bytearray()
        self.mark = 0
        self.fed = 0
        self.screen = self.stream = None
        try:
            import pyte
            self.screen = pyte.Screen(cols, rows)
            self.stream = pyte.ByteStream(self.screen)
        except ImportError:
            pass
        claim(name, self.env)
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(cwd or os.path.expanduser("~"))
            hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
            resource.setrlimit(resource.RLIMIT_NOFILE, (min(10240, hard), hard))
            args = ["attach", "-c", name] if layout is None else ["--session", name, "--new-session-with-layout", layout]
            os.execvpe("zellij", ["zellij", "--config", self.config] + args, self.env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def pump(self, secs):
        end = time.time() + secs
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if r:
                try:
                    self.out.extend(os.read(self.fd, 65536))
                except OSError:
                    return
        if self.stream is not None and self.fed < len(self.out):
            chunk = bytes(self.out[self.fed:])
            opened = max(chunk.rfind(b"\x1b_"), chunk.rfind(b"\x1bP"))
            if opened >= 0 and chunk.find(b"\x1b\\", opened) < 0:
                chunk = chunk[:opened]  # the rest of it comes with the next read
            self.stream.feed(QUERIES.sub(b"", chunk))
            self.fed += len(chunk)

    def key(self, data, wait=0.4):
        self.mark = len(self.out)
        os.write(self.fd, data)
        self.pump(wait)

    def text(self, since=None):
        s = self.out[self.mark if since is None else since:].decode("utf-8", "replace")
        s = re.sub(r"\x1b[_P][^\x1b]*\x1b\\", "", s)
        s = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", s)
        return re.sub(r"\x1b\][^\x07\x1b]*(\x07|\x1b\\)", "", s)

    def rows(self):
        if self.screen is None:
            return self.text(0).splitlines()[-self.nrows:]
        return list(self.screen.display)

    def row(self, index):
        return self.rows()[index]

    def action(self, *args):
        return subprocess.run(["zellij", "-s", self.name, "action"] + list(args),
                              capture_output=True, text=True, env=self.env)

    def pipe(self, name, payload, timeout=5):
        # stdin must be closed: with an open one `zellij pipe` waits for more input
        return subprocess.run(["zellij", "-s", self.name, "pipe", "--name", name, "--", payload],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, env=self.env,
                              timeout=timeout)

    def png(self, path, first=0, last=None, font=None, size=15, pad=10, left=0, right=None):
        """Paints rows first..last (columns left..right) of the screen the way the terminal shows
        them. Glyphs the font lacks are taken from the fallback fonts in ZC_SHOT_FALLBACK."""
        from PIL import Image, ImageDraw, ImageFont
        font_path = font or os.environ.get("ZC_SHOT_FONT") or os.path.expanduser(
            "~/Library/Fonts/HackNerdFontMono-Regular.ttf")
        regular = ImageFont.truetype(font_path, size)
        bold_path = font_path.replace("-Regular", "-Bold")
        bold = ImageFont.truetype(bold_path if os.path.exists(bold_path) else font_path, size)
        cw = int(round(regular.getlength("M")))
        ch = int(size * 1.45)
        last = self.nrows if last is None else last
        right = self.cols if right is None else right
        fallbacks = [ImageFont.truetype(f, size) for f in (os.environ.get("ZC_SHOT_FALLBACK") or
                     "/System/Library/Fonts/Apple Symbols.ttf:/System/Library/Fonts/Menlo.ttc").split(":")
                     if os.path.exists(f)]
        known = {}

        def drawn(font, char):
            im = Image.new("L", (cw * 3, ch))
            ImageDraw.Draw(im).text((0, 0), char, font=font, fill=255)
            return im.tobytes()

        def has(font, char):  # a font draws every character it lacks the same way
            return drawn(font, char) != drawn(font, "\U0010fffe")

        def font_for(char, wanted):
            if char not in known:
                known[char] = None if has(regular, char) else next((f for f in fallbacks if has(f, char)), None)
            return known[char] or wanted

        named = {"black": "000000", "red": "cd3131", "green": "0dbc79", "brown": "e5e510",
                 "blue": "2472c8", "magenta": "bc3fbc", "cyan": "11a8cd", "white": "e5e5e5"}

        def rgb(value, default):
            if value == "default":
                value = default
            value = named.get(value, value)
            try:
                return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
            except (ValueError, IndexError):
                return tuple(int(default[i:i + 2], 16) for i in (0, 2, 4))

        base_bg, base_fg = "1e1e2e", "cdd6f4"
        img = Image.new("RGB", ((right - left) * cw + 2 * pad, (last - first) * ch + 2 * pad), rgb(base_bg, base_bg))
        draw = ImageDraw.Draw(img)
        for y in range(first, last):
            line = self.screen.buffer[y]
            for x in range(left, right):
                cell = line[x]
                fg, bg = rgb(cell.fg, base_fg), rgb(cell.bg, base_bg)
                if cell.reverse:
                    fg, bg = bg, fg
                x0, y0 = pad + (x - left) * cw, pad + (y - first) * ch
                draw.rectangle([x0, y0, x0 + cw - 1, y0 + ch - 1], fill=bg)
                if cell.data.strip():
                    draw.text((x0, y0 + int(size * 0.12)), cell.data,
                              font=font_for(cell.data, bold if cell.bold else regular), fill=fg)
        img.save(path)
        return path

    def close(self, delete=True):
        reap(self.pid, self.fd)
        if delete:
            for cmd in ("kill-session", "delete-session"):
                subprocess.run(["zellij", cmd, self.name], capture_output=True, env=self.env)

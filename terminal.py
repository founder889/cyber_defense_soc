#!/usr/bin/env python3
"""Interactive 6-Tier 3D SDS Enclave terminal (Standalone Dark Window + HD SIXEL Logo)."""
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, "src")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)


def resolve_file(*names: str) -> str:
    """Resolve an artifact/script path from either repo root or src/ (or assets/)."""
    for name in names:
        for base in (HERE, os.path.join(HERE, "src"), os.path.join(HERE, "assets")):
            cand = os.path.join(base, name)
            if os.path.exists(cand):
                return cand
    return os.path.join(HERE, names[0])


def spawn_dark_window() -> bool:
    """When run from an embedded terminal such as VS Code, relaunch in a standalone terminal window."""
    if "--windowed" in sys.argv or "--here" in sys.argv:
        return False

    script = os.path.abspath(__file__)

    if os.name == "nt":
        wt = shutil.which("wt.exe") or os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Microsoft", "WindowsApps", "wt.exe",
        )
        if wt and os.path.exists(wt):
            subprocess.Popen([
                wt, "--window", "new", "--size", "114,34",
                "new-tab", "--title", "QuantNature :: 6-Tier SDS Enclave", "-d", HERE,
                sys.executable, script, "--windowed",
            ])
            return True

        subprocess.Popen(
            [sys.executable, script, "--windowed"],
            cwd=HERE,
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
        return True

    elif sys.platform == "darwin":
        cmd = f'cd "{HERE}" && "{sys.executable}" "{script}" --windowed'
        subprocess.Popen([
            "osascript", "-e",
            f'tell application "Terminal" to do script "{cmd}"',
        ])
        return True

    else:
        for term in ("kitty", "alacritty", "gnome-terminal", "konsole", "xterm"):
            if shutil.which(term):
                if term == "gnome-terminal":
                    subprocess.Popen([term, "--", sys.executable, script, "--windowed"])
                else:
                    subprocess.Popen([term, "-e", sys.executable, script, "--windowed"])
                return True
    return False


# --- Forced deep-black background (#0A0D14) + QuantNature logo color palette ---
BG      = "\033[48;2;10;13;20m"
RESET   = f"\033[0m{BG}"
BOLD    = "\033[1m"
INDIGO  = "\033[38;2;95;92;225m"
BLUE    = "\033[38;2;55;140;240m"
CYAN    = "\033[38;2;0;205;235m"
TEAL    = "\033[38;2;40;230;190m"
GREEN   = "\033[38;2;85;240;145m"
AMBER   = "\033[38;2;255;195;75m"
RED     = "\033[38;2;255;90;110m"
GRAY    = "\033[38;2;140;150;170m"
WHITE   = "\033[38;2;238;244;255m"

GRADIENT = [INDIGO, BLUE, CYAN, TEAL, GREEN]

BANNER_LINES = r"""
  ___                  _   _   _       _
 / _ \ _   _  __ _ _ _| |_| \ | | __ _| |_ _   _ _ __ ___
| | | | | | |/ _` | '_| __|  \| |/ _` | __| | | | '__/ _ \
| |_| | |_| | (_| | | | |_| |\  | (_| | |_| |_| | | |  __/
 \__\_\\__,_|\__,_|_|  \__|_| \_|\__,_|\__|\__,_|_|  \___|
""".strip("\n").splitlines()


def _query_vt(seq: str, terminator: str, timeout: float = 0.12) -> str:
    """Send a VT control sequence to the terminal and safely read the response."""
    if os.name == "nt":
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()
        sys.stdout.write(seq)
        sys.stdout.flush()
        buf = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                buf.append(ch)
                if ch == terminator:
                    break
            else:
                time.sleep(0.004)
        drain = time.monotonic() + 0.015
        while time.monotonic() < drain:
            if msvcrt.kbhit():
                buf.append(msvcrt.getwch())
            else:
                time.sleep(0.002)
        return "".join(buf)
    else:
        import select, termios, tty
        if not sys.stdin.isatty():
            return ""
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            sys.stdout.write(seq)
            sys.stdout.flush()
            buf = []
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                rem = max(0.0, deadline - time.monotonic())
                r, _, _ = select.select([fd], [], [], rem)
                if not r:
                    break
                ch = os.read(fd, 1).decode("latin1", errors="ignore")
                buf.append(ch)
                if ch == terminator:
                    break
            return "".join(buf)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


def detect_sixel_and_cell() -> tuple[bool, int, int]:
    """Query whether the terminal supports SIXEL graphics and its cell pixel size."""
    da = _query_vt("\033[c", "c")
    m_da = re.search(r"\033\[\?([0-9;]+)c", da)
    has_sixel = bool(m_da and "4" in m_da.group(1).split(";"))

    cell_w, cell_h = 10, 20
    if has_sixel:
        xt = _query_vt("\033[16t", "t")
        m_xt = re.search(r"\033\[6;(\d+);(\d+)t", xt)
        if m_xt:
            ch, cw = int(m_xt.group(1)), int(m_xt.group(2))
            if 4 <= cw <= 60 and 6 <= ch <= 120:
                cell_w, cell_h = cw, ch
    return has_sixel, cell_w, cell_h


def strip_white_bg(img, threshold: int = 210):
    """Automatically make the white background outside the PNG transparent."""
    w, h = img.size
    px = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    if all(px[x, y][3] < 128 for x, y in corners):
        return img

    visited = set()
    q = deque()
    for cx, cy in corners:
        r, g, b, a = px[cx, cy]
        if a >= 128 and r >= threshold and g >= threshold and b >= threshold:
            q.append((cx, cy))
            visited.add((cx, cy))

    while q:
        x, y = q.popleft()
        px[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in visited:
                r, g, b, a = px[nx, ny]
                if a >= 128 and r >= threshold and g >= threshold and b >= threshold:
                    visited.add((nx, ny))
                    q.append((nx, ny))
    return img


def encode_sixel(img) -> str:
    """Encode a Pillow RGBA image as a high-resolution SIXEL stream."""
    from PIL import Image

    px_w, px_h = img.size
    alpha = [a for (_, _, _, a) in img.getdata()]
    q_img = img.convert("RGB").quantize(colors=250, method=Image.Quantize.MEDIANCUT)
    pal = q_img.getpalette()
    idx_data = list(q_img.getdata())

    used = sorted({idx_data[i] for i, a in enumerate(alpha) if a > 90})
    out = [f'\033P0;1q"1;1;{px_w};{px_h}']
    for c in used:
        r = round(pal[c * 3] * 100 / 255)
        g = round(pal[c * 3 + 1] * 100 / 255)
        b = round(pal[c * 3 + 2] * 100 / 255)
        out.append(f"#{c + 1};2;{r};{g};{b}")

    num_bands = (px_h + 5) // 6
    for band_idx, y0 in enumerate(range(0, px_h, 6)):
        band_end = min(y0 + 6, px_h)
        band_colors = sorted({
            idx_data[y * px_w + x]
            for y in range(y0, band_end)
            for x in range(px_w)
            if alpha[y * px_w + x] > 90
        })
        if not band_colors:
            if band_idx < num_bands - 1:
                out.append("-")
            continue

        for ci, c in enumerate(band_colors):
            chars = []
            for x in range(px_w):
                mask = 0
                for bit in range(6):
                    yy = y0 + bit
                    if yy < px_h:
                        pos = yy * px_w + x
                        if alpha[pos] > 90 and idx_data[pos] == c:
                            mask |= (1 << bit)
                chars.append(chr(63 + mask))

            while chars and chars[-1] == "?":
                chars.pop()
            if not chars:
                continue

            rle = []
            prev = chars[0]
            run = 1
            for ch in chars[1:]:
                if ch == prev:
                    run += 1
                else:
                    rle.append(f"!{run}{prev}" if run >= 4 else prev * run)
                    prev = ch
                    run = 1
            rle.append(f"!{run}{prev}" if run >= 4 else prev * run)

            if ci > 0:
                out.append("$")
            out.append(f"#{c + 1}" + "".join(rle))

        if band_idx < num_bands - 1:
            out.append("-")

    out.append("\033\\")
    return "".join(out)


def render_logo_blocks(img, width: int = 26) -> list[str]:
    """Half-block fallback renderer for terminals without SIXEL support."""
    from PIL import Image
    resample = getattr(Image, "Resampling", Image).LANCZOS
    height = width if width % 2 == 0 else width + 1
    small = img.resize((width, height), resample)
    px = small.load()
    lines = []
    for y in range(0, height, 2):
        row = []
        for x in range(width):
            r1, g1, b1, a1 = px[x, y]
            r2, g2, b2, a2 = px[x, y + 1]
            t, b = a1 > 70, a2 > 70
            if not t and not b:
                row.append(" ")
            elif t and not b:
                row.append(f"\033[38;2;{r1};{g1};{b1}m{BG}▀{RESET}")
            elif not t and b:
                row.append(f"\033[38;2;{r2};{g2};{b2}m{BG}▄{RESET}")
            else:
                row.append(f"\033[38;2;{r1};{g1};{b1}m\033[48;2;{r2};{g2};{b2}m▀{RESET}")
        lines.append("".join(row))
    return lines


def paint_black_screen() -> None:
    sys.stdout.write(f"{BG}\033[2J\033[H")
    sys.stdout.flush()


def print_splash(die_name: str, is_provisioned: bool, term_caps: tuple[bool, int, int]) -> None:
    logo_path = resolve_file("logo.png")
    has_sixel, cell_w, cell_h = term_caps

    right_lines = [
        f"{BOLD}{color}{line}{RESET}"
        for color, line in zip(GRADIENT, BANNER_LINES)
    ]
    die_badge = f"{TEAL}PROVISIONED (891-Pin){RESET}" if is_provisioned else f"{AMBER}BLANK (1147-Pin){RESET}"
    right_lines += [
        "",
        f"  {BOLD}{WHITE}6-TIER 3D MONOLITHIC SDS SECURE ENCLAVE (V2.1){RESET}",
        f"  {GRAY}Compiled-Code Silicon · 18,206 gates · 14-layer BEOL · AVX2 TDR{RESET}",
        f"  {CYAN}───────────────────────────────────────────────────────────────{RESET}",
        f"  {INDIGO}●{RESET} {GRAY}Die Image :{RESET} {WHITE}{die_name}{RESET} [{die_badge}]",
        f"  {BLUE}●{RESET} {GRAY}Tiers 0-5 :{RESET} {TEAL}ABI{RESET} · {CYAN}SRI{RESET} · {TEAL}Sentry{RESET} · {CYAN}HPC{RESET} · {BLUE}Leukocyte{RESET} · {INDIGO}Undertaker{RESET}",
        f"  {CYAN}●{RESET} {GRAY}Commands  :{RESET} Type {BOLD}{WHITE}'help'{RESET} to inspect interface",
    ]

    logo_status = "OK"
    pil_img = None
    if not os.path.exists(logo_path):
        logo_status = "NO_FILE"
    else:
        try:
            from PIL import Image, ImageOps
            raw = Image.open(logo_path).convert("RGBA")
            resample = getattr(Image, "Resampling", Image).LANCZOS
            if has_sixel:
                target_rows = 12
                px_h = ((target_rows * cell_h + 5) // 6) * 6
                px_w = px_h
                pil_img = ImageOps.contain(raw, (px_w, px_h), method=resample)
                pil_img = strip_white_bg(pil_img, threshold=210)
            else:
                pil_img = strip_white_bg(raw.resize((120, 120), resample), threshold=210)
        except ImportError:
            logo_status = "NO_PIL"

    if pil_img is not None and has_sixel:
        px_w, px_h = pil_img.size
        logo_cols = math.ceil(px_w / cell_w)
        logo_rows = math.ceil(px_h / cell_h)
        sixel_data = encode_sixel(pil_img)

        start_row = 2
        text_col = 3 + logo_cols + 3
        sys.stdout.write(f"\033[{start_row};3H{sixel_data}")
        for idx, line in enumerate(right_lines):
            sys.stdout.write(f"\033[{start_row + idx};{text_col}H{line}")
        end_row = start_row + max(logo_rows, len(right_lines)) + 1
        sys.stdout.write(f"\033[{end_row};1H")
        sys.stdout.flush()
    elif pil_img is not None:
        logo_lines = render_logo_blocks(pil_img, width=26)
        print()
        total = max(len(logo_lines), len(right_lines))
        for i in range(total):
            left = logo_lines[i] if i < len(logo_lines) else " " * 26
            right = right_lines[i] if i < len(right_lines) else ""
            print(f"  {left}   {right}")
        print()
    else:
        print()
        for line in right_lines:
            print(f"  {line}")
        print()

    if logo_status == "NO_PIL":
        log("ERR", f"Pillow is required to display the logo → {WHITE}pip install pillow{RESET}")
    elif logo_status == "NO_FILE":
        log("ERR", f"logo.png file not found → {GRAY}{logo_path}{RESET}")


def log(tag: str, msg: str) -> None:
    styles = {
        "INF": f"{CYAN}[INF]{RESET}",
        "OK":  f"{GREEN}[OK ]{RESET}",
        "ERR": f"{RED}[ERR]{RESET}",
        "HUD": f"{INDIGO}[HUD]{RESET}",
        "?":   f"{AMBER}[ ? ]{RESET}",
    }
    print(f"  {styles.get(tag, tag)} {msg}")


def _enclave_flags(enclave) -> tuple[bool, bool]:
    if enclave is None or not enclave.mounted:
        return False, False
    return (
        enclave.engine.get_net(enclave.PIN_CLAMP_ACTIVE),
        enclave.engine.get_net(enclave.PIN_DEADLOCK_STAT),
    )


def get_prompt(enclave, slot_count: int) -> str:
    if enclave is None or not enclave.mounted:
        state_badge = f"{GRAY}UNMOUNTED{RESET}"
        arrow_color = BLUE
    else:
        clamped, deadlocked = _enclave_flags(enclave)
        if deadlocked:
            state_badge = f"{RED}{BOLD}DEADLOCKED{RESET}"
            arrow_color = RED
        elif clamped:
            state_badge = f"{RED}{BOLD}CLAMPED{RESET}"
            arrow_color = RED
        else:
            state_badge = f"{TEAL}{BOLD}LIVE·L3{RESET}"
            arrow_color = TEAL

    top = (
        f"{BLUE}┌──({BOLD}{CYAN}QuantNature{BLUE}◈{INDIGO}6Tier-SDS{BLUE})-"
        f"[{state_badge}{BLUE}]-[{WHITE}slots:{slot_count}{BLUE}]{RESET}"
    )
    bottom = f"{BLUE}└─{arrow_color}❯{RESET} "
    return f"\n{top}\n{bottom}"


def print_help() -> None:
    print(f"\n  {CYAN}╭─ AVAILABLE COMMANDS ──────────────────────────────────────────────────────────╮{RESET}")
    cmds = [
        ("provision",               "Burn 128-bit eFuse keys & cut 256 pins (1147 -> 891)"),
        ("mount",                   "Compile/load CCS, pin L3 cache, run ABI+SRI & activate"),
        ("write <addr> <value>",    "Scramble & commit 64-bit plaintext to encrypted RAM"),
        ("read <addr>",             "Restore 64-bit plaintext from encrypted RAM slot"),
        ("remember <sig32>",        "Lock 32-bit threat signature into Tier 3 (HPC) memory"),
        ("recall <sig32> [thresh]", "Probe Tier 3 CAM for mutated payload resonance (<=133.5ps)"),
        ("tdr [tap_mask]",          "Run Tier 1 AVX2 Telegrapher FDTD wave check (0=clean, 0xFFF=tap)"),
        ("cache",                   "Measure real L3 cache-pinned vs 64MB DRAM latency"),
        ("rescue <admin_key>",      "Discharge Circuit-SAT deadlock with 128-bit Admin Key"),
        ("status",                  "Show live HUD (CCS backend, slots, clamp/deadlock flags)"),
        ("inspect",                 "Inspect .npz arrays & SHA-256 safely"),
        ("dismantle",               "0.00V rail discharge, unlock RAM, and wipe slots"),
        ("clear",                   "Clear screen and redraw banner"),
        ("quit / exit",             "Dismantle cleanly and exit terminal"),
    ]
    for cmd, desc in cmds:
        print(f"  {CYAN}│{RESET}  {BOLD}{TEAL}{cmd:<25}{RESET} {GRAY}{desc}{RESET}")
    print(f"  {CYAN}╰───────────────────────────────────────────────────────────────────────────────╯{RESET}")


def run_terminal() -> None:
    if os.name == "nt":
        os.system("")
        if not os.environ.get("WT_SESSION"):
            os.system("mode con: cols=114 lines=34")
            try:
                import ctypes
                ctypes.windll.kernel32.SetConsoleTitleW("QuantNature :: 6-Tier SDS Enclave")
            except Exception:
                pass

    term_caps = detect_sixel_and_cell()
    paint_black_screen()

    prov = resolve_file("provisioned_6tier_soc_3d_die.npz")
    blank = resolve_file("blank_6tier_soc_3d_die.npz")
    is_prov = os.path.exists(prov)
    die_name = os.path.basename(prov if is_prov else blank)

    print_splash(die_name, is_prov, term_caps)
    log("INF", f"System ready. Target Die: {WHITE}{die_name}{RESET}")

    enclave = None
    slots = {}
    counters = {"writes": 0, "readbacks": 0, "clamps": 0, "matches": 0}

    try:
        while True:
            try:
                line = input(get_prompt(enclave, len(slots))).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                log("INF", "Session terminated.")
                break

            if not line:
                continue

            parts = line.split()
            cmd = parts[0].lower()

            try:
                if cmd in ("quit", "exit"):
                    log("INF", "Shutting down SDS Enclave terminal.")
                    break

                elif cmd == "clear":
                    is_prov = os.path.exists(prov)
                    die_name = os.path.basename(prov if is_prov else blank)
                    paint_black_screen()
                    print_splash(die_name, is_prov, term_caps)

                elif cmd == "help":
                    print_help()

                elif cmd == "provision":
                    prov_script = resolve_file("provision_user_key.py")
                    if not os.path.exists(prov_script):
                        log("ERR", f"provision_user_key.py not found: {prov_script}")
                        continue
                    log("INF", "Executing in-situ eFuse burn-in & full constant folding...")
                    subprocess.run([sys.executable, prov_script], check=False)
                    is_prov = os.path.exists(prov)
                    die_name = os.path.basename(prov if is_prov else blank)

                elif cmd == "mount":
                    from sds_enclave_driver import SDSEnclave, EnclaveSecurityBreachError
                    if not os.path.exists(prov):
                        log("ERR", "No provisioned die. Type 'provision' first.")
                        continue
                    if enclave is not None and enclave.mounted:
                        enclave.dismantle()
                    try:
                        enclave = SDSEnclave.mount(prov)
                        cinfo = enclave.verify_cache_residency(iters=50000)
                        tdr = getattr(enclave, "last_tdr_telemetry", {})
                        log("OK", f"Mounted ({WHITE}{cinfo.get('backend')}{RESET}). "
                                  f"Footprint={CYAN}{cinfo.get('footprint_kb', 0):.1f}KB{RESET}, "
                                  f"Locked={GREEN}{cinfo.get('ram_locked')}{RESET}, "
                                  f"TDR={WHITE}0x{tdr.get('word', 0):08X}{RESET} ({tdr.get('us', 0):.1f}us)")
                    except EnclaveSecurityBreachError as e:
                        log("ERR", str(e))

                elif cmd == "write" and len(parts) == 3:
                    from sds_enclave_driver import EnclaveSecurityBreachError
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    addr, val = int(parts[1], 0), int(parts[2], 0)
                    try:
                        scrambled = enclave.secure_write(addr, val)
                        slots[addr] = scrambled
                        counters["writes"] += 1
                        log("OK", f"Scrambled → RAM [{WHITE}0x{addr:X}{RESET}]: {CYAN}0x{scrambled:016X}{RESET}")
                    except EnclaveSecurityBreachError as e:
                        counters["clamps"] += 1
                        log("ERR", str(e))

                elif cmd == "read" and len(parts) == 2:
                    from sds_enclave_driver import EnclaveSecurityBreachError
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    addr = int(parts[1], 0)
                    if addr not in slots:
                        log("ERR", "Empty slot.")
                        continue
                    try:
                        plain = enclave.secure_read(addr, slots[addr])
                        counters["readbacks"] += 1
                        log("OK", f"Plaintext restored [{WHITE}0x{addr:X}{RESET}]: {GREEN}0x{plain:016X}{RESET}")
                    except EnclaveSecurityBreachError as e:
                        counters["clamps"] += 1
                        log("ERR", str(e))

                elif cmd == "remember" and len(parts) == 2:
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    sig = int(parts[1], 0) & 0xFFFFFFFF
                    enclave.remember(sig)
                    log("OK", f"Tier 3 (HPC) committed threat engram: {AMBER}0x{sig:08X}{RESET}")

                elif cmd == "recall" and len(parts) in (2, 3):
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    probe = int(parts[1], 0) & 0xFFFFFFFF
                    thresh = int(parts[2], 0) if len(parts) == 3 else 10
                    hit, slot_id = enclave.recall(probe, threshold=thresh)
                    if hit:
                        counters["matches"] += 1
                        log("OK", f"HPC CAM Resonance: {RED}MATCH=True{RESET} in {WHITE}Slot [{slot_id}]{RESET} (thresh<={thresh}b)")
                    else:
                        log("INF", f"HPC CAM Resonance: {GREEN}MATCH=False{RESET} (no known engram within {thresh}b)")

                elif cmd == "tdr" and len(parts) in (1, 2):
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    tap_mask = int(parts[1], 0) if len(parts) == 2 else 0
                    eng = enclave.engine
                    word, us, mean_v = eng.solve_tdr_wave(tap_mask=tap_mask)
                    eng.set_bus_nets(enclave.PIN_TDR_IDEAL_WAVE, 0xFFFFFFFF)
                    eng.set_bus_nets(enclave.PIN_TDR_REFL_WAVE, word)
                    eng.set_net(enclave.PIN_SCAN_START, True)
                    eng.eval_comb()
                    quenched = eng.get_net(enclave.NET_SCAN_QUENCH)
                    eng.set_net(enclave.PIN_SCAN_START, False)
                    eng.set_bus_nets(enclave.PIN_TDR_REFL_WAVE, 0xFFFFFFFF)
                    eng.eval_comb()
                    st = f"{RED}QUENCHED (0.00V){RESET}" if quenched else f"{GREEN}PRISTINE (1.10V){RESET}"
                    log("HUD", f"AVX2 FDTD TDR: Word={CYAN}0x{word:08X}{RESET} | MeanV={WHITE}{mean_v:.3f}V{RESET} | "
                               f"Time={WHITE}{us:.1f}us{RESET} | Tier1={st}")

                elif cmd == "cache":
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    info = enclave.verify_cache_residency()
                    if not info.get("native_ccs"):
                        log("INF", f"Backend: {info.get('backend')}")
                    else:
                        log("HUD", f"Footprint={CYAN}{info['footprint_kb']:.2f}KB{RESET} | "
                                   f"64B-Aligned={GREEN}{info['aligned_64b']}{RESET} | "
                                   f"Locked={GREEN}{info['ram_locked']}{RESET} | "
                                   f"L3={TEAL}{info['enclave_cache_ns']:.2f}ns{RESET} vs "
                                   f"DRAM={AMBER}{info['cold_dram_ns']:.2f}ns{RESET} "
                                   f"({WHITE}{info['cache_speedup_x']:.2f}x{RESET}) | "
                                   f"Tick={WHITE}{info['full_tick_us']:.1f}us{RESET}")

                elif cmd == "rescue" and len(parts) == 2:
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted. Type 'mount' first.")
                        continue
                    adm = int(parts[1], 0)
                    if enclave.admin_rescue(adm):
                        enclave._boot_sequence()
                        log("OK", "Admin trapdoor matched! Circuit-SAT deadlock discharged.")
                    else:
                        log("ERR", "Invalid 128-bit Admin Key. Deadlock stasis maintained at 0.00V.")

                elif cmd == "status":
                    if enclave is None or not enclave.mounted:
                        log("HUD", f"State: {GRAY}UNMOUNTED{RESET}  |  Active Slots: {WHITE}{len(slots)}{RESET}")
                    else:
                        clamped, deadlocked = _enclave_flags(enclave)
                        st = f"{RED}DEADLOCKED{RESET}" if deadlocked else (f"{RED}CLAMPED{RESET}" if clamped else f"{TEAL}LIVE{RESET}")
                        log("HUD", f"State: {st}  |  Backend: {WHITE}{enclave.engine.backend_label}{RESET}  |  "
                                   f"Slots: {WHITE}{len(slots)}{RESET}  |  Clamp: {clamped}  |  Deadlock: {deadlocked}")
                        log("HUD", f"Counters: writes={counters['writes']} readbacks={counters['readbacks']} clamps={counters['clamps']} matches={counters['matches']}")
                        log("HUD", "Tiers: ABI framing · SRI TDR/canary · Sentry scramble · HPC recall · Leukocyte scan watch · Undertaker clamp")
                        log("HUD", f"Die: 18,206 gates · 14-layer BEOL · 891-pin provisioned · slots={len(slots)}")

                elif cmd == "dismantle":
                    if enclave is None or not enclave.mounted:
                        log("ERR", "Not mounted.")
                        continue
                    enclave.dismantle()
                    enclave = None
                    slots.clear()
                    log("OK", "Enclave dismantled. 0.00V discharged, RAM unlocked, slots wiped.")

                elif cmd == "inspect":
                    insp = resolve_file("inspect_netlist.py")
                    target = prov if os.path.exists(prov) else blank
                    if os.path.exists(insp) and os.path.exists(target):
                        subprocess.run([sys.executable, insp, target], check=False)
                    else:
                        cli = resolve_file("cli.py")
                        subprocess.run([sys.executable, cli, "inspect"], check=False)

                else:
                    log("?", "Unknown command or invalid arguments. Type 'help'.")

            except ValueError:
                log("ERR", "Invalid number format. Use decimal or hex (e.g., 0x20000040).")
    finally:
        if enclave is not None and enclave.mounted:
            enclave.dismantle()


if __name__ == "__main__":
    if spawn_dark_window():
        sys.exit(0)
    try:
        run_terminal()
    except Exception:
        import traceback
        traceback.print_exc()
        if "--windowed" in sys.argv:
            input("\n[!] An error occurred. Press Enter to close the window...")
    finally:
        sys.stdout.write("\033[0m")
        sys.stdout.flush()
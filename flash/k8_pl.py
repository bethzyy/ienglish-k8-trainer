#!/usr/bin/env python3
"""
K8 (MT6737M, hwcode 0x335) preloader-mode one-shot tool.
Catches the 2.7s preloader USB window, probes MISC/WDT registers (read-only),
and optionally sets BOOT_MISC0 so the next reset/power-on goes straight to BROM
download mode WITHOUT pressing buttons.

Env switches:
  K8_PL_PORT        serial port (default COM5, the K8 preloader VCOM)
  K8_PL_SETBROM=1   write BOOT_MISC0 = USBDL_EN | timeout | MAGIC  (default off)
  K8_PL_TIMEOUT_MS  BOOT_MISC0 timeout in ms (default 7200000 = 2h). 0 = never.
  K8_PL_JUMP0=1     after writing, jump to 0x0 (BROM) to re-enter BROM immediately (default off)
"""
import os
import sys
import time
import logging

os.chdir(r"C:\D\CAIE_tool\mtkclient")
sys.path.insert(0, r"C:\D\CAIE_tool\mtkclient")

from mtkclient.Library.mtk_class import Mtk            # noqa: E402
from mtkclient.config.mtk_config import MtkConfig       # noqa: E402
from mtkclient.Library.Connection import seriallib      # noqa: E402
import serial                                          # noqa: E402


def _fast_connect(self, ep_in=-1, ep_out=-1):
    """Bypass list_ports.comports() (blocks 80s+ during the preloader loop).
    Probe the known port directly; fail fast when absent."""
    if self.connected:
        return True
    try:
        self.device = serial.Serial(port=self.portname, baudrate=115200, bytesize=serial.EIGHTBITS,
                                    parity=serial.PARITY_NONE, stopbits=serial.STOPBITS_ONE,
                                    timeout=float(os.environ.get("K8_SERIAL_TIMEOUT", "500")) / 1000.0,
                                    write_timeout=(float(os.environ["K8_WRITE_TIMEOUT"]) if os.environ.get("K8_WRITE_TIMEOUT") else None),
                                    xonxoff=False, dsrdtr=False, rtscts=False)
    except Exception as e:  # noqa: BLE001
        self.connected = False
        self.debug(f"probe {self.portname}: {type(e).__name__}")
        return False
    self.connected = self.device.is_open
    if self.connected:
        self.info(f"[K8PL] opened {self.portname} directly")
    return True


seriallib.SerialClass.connect = _fast_connect

PORT = os.environ.get("K8_PL_PORT", "COM5")
SETBROM = os.environ.get("K8_PL_SETBROM", "0") == "1"
TIMEOUT_MS = int(os.environ.get("K8_PL_TIMEOUT_MS", "7200000"))
JUMP0 = os.environ.get("K8_PL_JUMP0", "0") == "1"

# 0x6735 family (from mtkclient exploit_handler.py comments); 0x335 chipconfig lacks misc_lock
MISC_BASE = 0x10000800
BOOT_MISC0 = 0x10000818
MISC_LOCK = 0x10000838
RST_CON = 0x10000840
WDT_A = 0x10212000   # 0x335 chipconfig watchdog
WDT_B = 0x10007000   # generic MTK watchdog

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def log(msg):
    print(f"[K8PL] {msg}", flush=True)


def rd(pl, name, addr, n=4):
    try:
        r = pl.read32(addr, n)
        vals = r[0] if isinstance(r, tuple) else r
        if vals is None:
            log(f"{name} @{addr:#010x}: None")
            return None
        log(f"{name} @{addr:#010x}: " + " ".join(f"{v:08x}" for v in vals))
        return list(vals)
    except Exception as e:  # noqa: BLE001
        log(f"{name} @{addr:#010x}: ERR {e}")
        return None


def main():
    config = MtkConfig(loglevel=logging.INFO, gui=None, guiprogress=None)
    mtk = Mtk(config=config, loglevel=logging.INFO, serialportname=PORT)
    pl = mtk.preloader

    log(f"waiting for preloader on {PORT} (SETBROM={SETBROM} TIMEOUT_MS={TIMEOUT_MS} JUMP0={JUMP0}) ...")
    t0 = time.time()
    if not pl.init():
        log(f"INIT FAILED after {time.time() - t0:.1f}s")
        return 1
    log(f"CONNECTED in {time.time() - t0:.1f}s hwcode={config.hwcode:#x} hwver={config.hwver:#x} "
        f"pid={mtk.port.cdc.pid:#x} blver={getattr(config, 'blver', '?')} bromver={getattr(config, 'bromver', '?')}")
    log(f"target_config={config.target_config}")

    # ---- read-only probes (ordered: known-good first, then candidates) -----
    rd(pl, "WDT_A 0x10212000", WDT_A, 8)                  # 0x335 chipconfig watchdog, known mapped
    candA = rd(pl, "MISC-A 0x10000810..84F", 0x10000810, 16)   # per exploit_handler 0x6735 comment
    candB = rd(pl, "MISC-B 0x10001810..84F", 0x10001810, 16)   # per 0x326 (MT6735M) chipconfig layout
    rd(pl, "WDT_B 0x10007000", WDT_B, 8)
    rd(pl, "BROM vec 0x0", 0x0, 4)

    def live(v):
        return v is not None and not (all(x == 0 for x in v) or all(x == 0xFFFFFFFF for x in v))

    if live(candA):
        misc_lock, tag = 0x10000838, "A(0x100008xx)"
    elif live(candB):
        misc_lock, tag = 0x10001838, "B(0x100018xx)"
    else:
        misc_lock, tag = None, "none"
    log(f"MISC layout decision: {tag}")

    ok = misc_lock is not None
    if not ok:
        log("No live MISC block found -> NOT writing BOOT_MISC0")
    elif SETBROM:
        # ---- write BOOT_MISC0 ---------------------------------------------
        config.chipconfig.misc_lock = misc_lock
        log(f"reset_to_brom(en=True, timeout={TIMEOUT_MS}ms) misc_lock={misc_lock:#x}")
        try:
            pl.reset_to_brom(en=True, timeout=TIMEOUT_MS)
        except Exception as e:  # noqa: BLE001
            log(f"reset_to_brom EXC {e}")
        rd(pl, "MISC after", misc_lock - 0x28, 16)
        if JUMP0:
            log("jump to 0x0 (BROM) ...")
            try:
                pl.send_da(0, 0x100, 0x100, b"\x00" * 0x100)
                log(f"jump_da(0) -> {pl.jump_da(0)}")
            except Exception as e:  # noqa: BLE001
                log(f"jump_da EXC {e}")
    else:
        log("SETBROM=0 -> read-only, nothing written")

    try:
        mtk.port.close()
    except Exception:  # noqa: BLE001
        pass
    log("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

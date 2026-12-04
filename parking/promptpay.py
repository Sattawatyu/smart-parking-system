"""Thai PromptPay QR payload (EMVCo merchant-presented QR), so customers can scan and pay the exact amount."""
import re


def _field(tag, value):
    return f"{tag}{len(value):02d}{value}"


def crc16(data: str) -> str:
    crc = 0xFFFF
    for byte in data.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return f"{crc:04X}"


def payload(target: str, amount: float | None = None) -> str:
    """``target`` is a mobile number (08x-xxx-xxxx), a 13-digit tax/citizen ID or a 15-digit e-wallet ID."""
    digits = re.sub(r"\D", "", target or "")
    if len(digits) == 10 and digits.startswith("0"):
        account = _field("01", "0066" + digits[1:])
    elif len(digits) == 13:
        account = _field("02", digits)
    elif len(digits) == 15:
        account = _field("03", digits)
    else:
        raise ValueError("PromptPay ID must be a 10-digit mobile number, 13-digit tax ID or 15-digit e-wallet ID")
    data = (_field("00", "01") + _field("01", "12" if amount else "11")
            + _field("29", _field("00", "A000000677010111") + account)
            + _field("53", "764") + (_field("54", f"{amount:.2f}") if amount else "") + _field("58", "TH") + "6304")
    return data + crc16(data)

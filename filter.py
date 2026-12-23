import re
import urllib.request
from datetime import datetime, timedelta

# 1. 你关注的会议名单（以后增删直接改这里）
CONFERENCES = [
    "MobileHCI", "Mobile HCI",
    "IROS", "ICRA", "RSS", "CORL",
    "MMM", "ACL", "ICML", "UIST",
    "AAAI", "CVPR", "ICCV", "ECCV", "NeurIPS",
    "WWW", "TheWebConf",
    "CHI", "UbiComp", "IMWUT",
    "ICME", "ICMR", "IJCAI", "ICWSM", "ICASSP", "IUI",
]

# 只保留最近 N 天到未来的日程（想保留所有历史记录可改为 None）
KEEP_PAST_DAYS = 180

SOURCE_URLS = [
    "https://ccfddl.com/conference/deadlines_zh.ics",
    "https://ccfddl.com/conference/deadlines/deadlines_zh.ics",
    "https://ccfddl.github.io/conference/deadlines_zh.ics",
]

def fetch_ics():
    headers = {"User-Agent": "Mozilla/5.0"}
    for url in SOURCE_URLS:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode("utf-8")
                if "BEGIN:VCALENDAR" in text:
                    print(f"Loaded from: {url}")
                    return text
        except Exception as e:
            print(f"Failed {url}: {e}")
    raise RuntimeError("所有日历源均拉取失败")

def match_conference(text: str) -> bool:
    for conf in CONFERENCES:
        pattern = rf"(?<![A-Za-z]){re.escape(conf)}(?![A-Za-z])"
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False

def make_utc_vtimezone(tzid: str):
    m = re.fullmatch(r"UTC([+-])(\d{2}):(\d{2})", tzid)
    if not m:
        return None
    offset = f"{m.group(1)}{m.group(2)}{m.group(3)}"
    return (
        f"BEGIN:VTIMEZONE\r\n"
        f"TZID:{tzid}\r\n"
        f"BEGIN:STANDARD\r\n"
        f"DTSTART:19700101T000000\r\n"
        f"TZNAME:{tzid}\r\n"
        f"TZOFFSETFROM:{offset}\r\n"
        f"TZOFFSETTO:{offset}\r\n"
        f"END:STANDARD\r\n"
        f"END:VTIMEZONE"
    )

def filter_ics(raw_ics: str) -> str:
    # 保留原文件中的所有 VTIMEZONE 定义
    vtz_blocks = re.findall(r"BEGIN:VTIMEZONE.*?END:VTIMEZONE", raw_ics, re.DOTALL)
    defined_tzids = set()
    for blk in vtz_blocks:
        m = re.search(r"^TZID:(.+)$", blk, re.MULTILINE)
        if m:
            defined_tzids.add(m.group(1).strip())

    cal_header = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//会议截止日历//ccfddl.com//\r\n"
        "CALSCALE:GREGORIAN\r\n"
        "X-WR-CALNAME:My CCF Deadlines"
    )

    cutoff_str = (
        (datetime.utcnow() - timedelta(days=KEEP_PAST_DAYS)).strftime("%Y%m%d")
        if KEEP_PAST_DAYS is not None
        else None
    )

    parts = re.split(r"(?=BEGIN:VEVENT)", raw_ics)
    kept_events = []
    used_tzids = set()

    for block in parts[1:]:
        end_idx = block.find("END:VEVENT")
        if end_idx == -1:
            continue
        event_str = block[: end_idx + len("END:VEVENT")].strip()
        unfolded = re.sub(r"\r?\n[ \t]", "", event_str)

        # 优先按 X-CCFDDL-CONFERENCE 精准匹配，避免 AAMAS/ECAI 等误匹配
        m_conf = re.search(r"^X-CCFDDL-CONFERENCE:(.*)$", unfolded, re.MULTILINE)
        target = m_conf.group(1) if m_conf else ""
        if not target:
            m_sum = re.search(r"^SUMMARY(?:;[^:]*)?:(.*)$", unfolded, re.MULTILINE)
            target = m_sum.group(1) if m_sum else ""

        if not match_conference(target):
            continue

        # 过滤过早的历史日程
        if cutoff_str:
            m_dt = re.search(r"^DTSTART(?:;[^:]*)?:(\d{8})", unfolded, re.MULTILINE)
            if m_dt and m_dt.group(1) < cutoff_str:
                continue

        # 记录保留日程用到的所有时区
        for m_tz in re.finditer(r'TZID=(?:"([^"]+)"|([^:;]+))', unfolded):
            tz = m_tz.group(1) or m_tz.group(2)
            used_tzids.add(tz.strip())

        kept_events.append(event_str)

    # 自动补全缺失的 UTC±HH:MM 时区定义，保证 Mac 日历时间换算准确
    for tz in sorted(used_tzids - defined_tzids):
        blk = make_utc_vtimezone(tz)
        if blk:
            vtz_blocks.append(blk)

    print(f"Matched {len(kept_events)} events.")
    sections = [cal_header] + vtz_blocks + kept_events + ["END:VCALENDAR"]
    result = "\r\n".join(sections) + "\r\n"
    return result.replace("\r\n", "\n").replace("\n", "\r\n")

if __name__ == "__main__":
    raw = fetch_ics()
    filtered = filter_ics(raw)
    with open("my_deadlines.ics", "w", encoding="utf-8", newline="") as f:
        f.write(filtered)

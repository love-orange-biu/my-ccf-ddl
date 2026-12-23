import re
import urllib.request

# 1. 你关注的会议名单（以后想增删会议，直接改这里即可）
CONFERENCES = [
    "MobileHCI", "Mobile HCI",
    "IROS", "ICRA", "RSS", "CORL",
    "MMM", "ACL", "ICML", "UIST",
    "AAAI", "CVPR", "ICCV", "ECCV", "NeurIPS",
    "WWW", "TheWebConf",
    "CHI", "UbiComp", "IMWUT",
    "ICME", "ICMR", "IJCAI", "ICWSM", "ICASSP", "IUI",
]

# 上游 CCFDDL 日历源（自动按顺序尝试可用地址）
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

def match_conference(summary: str) -> bool:
    for conf in CONFERENCES:
        # 使用非英文字母边界，防止 CHI 误匹配 Machine、ACL 误匹配 NAACL
        pattern = rf"(?<![A-Za-z]){re.escape(conf)}(?![A-Za-z])"
        if re.search(pattern, summary, re.IGNORECASE):
            return True
    return False

def filter_ics(raw_ics: str) -> str:
    # 拆分头部和 VEVENT 块
    parts = re.split(r"(?=BEGIN:VEVENT)", raw_ics)
    header = parts[0]
    # 自定义订阅日历名称
    if "X-WR-CALNAME:" in header:
        header = re.sub(r"X-WR-CALNAME:.*", "X-WR-CALNAME:My CCF Deadlines", header)
    else:
        header = header.replace("BEGIN:VCALENDAR", "BEGIN:VCALENDAR\r\nX-WR-CALNAME:My CCF Deadlines", 1)

    kept_events = []
    for block in parts[1:]:
        end_idx = block.find("END:VEVENT")
        if end_idx == -1:
            continue
        event_str = block[: end_idx + len("END:VEVENT")]
        # 还原 RFC5545 折行后再匹配 SUMMARY
        unfolded = re.sub(r"\r?\n[ \t]", "", event_str)
        m = re.search(r"^SUMMARY(?:;[^:]*)?:(.*)$", unfolded, re.MULTILINE)
        if m and match_conference(m.group(1)):
            kept_events.append(event_str)

    print(f"Matched {len(kept_events)} events.")
    return header.rstrip() + "\r\n" + "\r\n".join(kept_events) + "\r\nEND:VCALENDAR\r\n"

if __name__ == "__main__":
    raw = fetch_ics()
    filtered = filter_ics(raw)
    with open("my_deadlines.ics", "w", encoding="utf-8", newline="") as f:
        f.write(filtered)

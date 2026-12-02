#!/usr/bin/env python3
"""Daily auto-updater for SysIntern Radar (prunes expired roles & fetches public feeds)."""
import datetime
import json
import os
import re
import urllib.request

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "internships.json")

INCLUDE_KEYWORDS = [
    "c++", "rust", "linux", "kernel", "embedded", "firmware", "rtos",
    "verilog", "fpga", "microcontroller", "stm32", "esp32", "cybersecurity",
    "security", "network", "systems", "compiler", "low-level", "silicon", "vlsi"
]
EXCLUDE_KEYWORDS = ["react", "angular", "wordpress", "shopify", "ui/ux", "figma", "seo", "marketing"]


def is_expired(item, today):
    dl = item.get("deadline")
    if dl:
        try:
            d = datetime.date.fromisoformat(dl)
            if d < today:
                return True
        except ValueError:
            pass
    posted = item.get("posted")
    if not dl and posted:
        try:
            p = datetime.date.fromisoformat(posted)
            if (today - p).days > 45:
                return True
        except ValueError:
            pass
    return False


def matches_profile(text):
    t = text.lower()
    if any(ex in t for ex in EXCLUDE_KEYWORDS):
        return False
    is_intern = "intern" in t or "fellowship" in t or "apprentice" in t
    has_skill = any(k in t for k in INCLUDE_KEYWORDS)
    return is_intern and has_skill


def fetch_remotive(today):
    results = []
    url = "https://remotive.com/api/remote-jobs?category=software-dev"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SysInternRadar/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for job in data.get("jobs", []):
            title = job.get("title", "")
            loc = job.get("candidate_required_location", "Remote")
            desc = re.sub(r"<[^>]+>", " ", job.get("description", ""))
            if not matches_profile(f"{title} {desc[:500]}"):
                continue
            if not any(x in loc.lower() for x in ["worldwide", "anywhere", "india", "apac", "asia"]):
                continue
            posted = (job.get("publication_date") or "")[:10] or today.isoformat()
            results.append({
                "id": f"remotive-{job.get('id')}",
                "company": job.get("company_name", "Remote Company"),
                "title": title,
                "domain": "Systems & Linux",
                "location": f"Remote ({loc})",
                "locationBucket": "Remote",
                "stipend": job.get("salary") or "Paid (Remote)",
                "duration": "Internship",
                "deadline": None,
                "posted": posted,
                "matchScore": 86,
                "skills": [t for t in job.get("tags", [])[:5]] or ["Systems", "Remote"],
                "summary": desc.strip()[:220] + "...",
                "eligibility": f"Remote ({loc}). Pulled automatically from Remotive public feed.",
                "url": job.get("url")
            })
    except Exception as exc:
        print(f"Remotive fetch skipped: {exc}")
    return results


def main():
    today = datetime.date.today()
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        payload = json.load(f)

    existing = [item for item in payload.get("items", []) if not is_expired(item, today)]
    seen_urls = {item["url"] for item in existing if item.get("url")}

    fresh = fetch_remotive(today)
    for item in fresh:
        if item.get("url") and item["url"] not in seen_urls and not is_expired(item, today):
            existing.append(item)
            seen_urls.add(item["url"])

    out = {
        "updatedAt": today.isoformat(),
        "items": existing
    }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"Updated internships.json: {len(existing)} active items as of {today.isoformat()}")


if __name__ == "__main__":
    main()

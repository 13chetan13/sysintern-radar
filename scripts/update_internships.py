#!/usr/bin/env python3
"""Daily auto-updater for SysIntern Radar: syncs from Google Sheet CSV + Remotive & prunes expired roles."""
import csv
import datetime
import io
import json
import os
import re
import urllib.request

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "internships.json")
SHEET_CSV_URL = "https://docs.google.com/spreadsheets/d/1PkkGT7Q5WutVshT_idbA30m4yx8LI23gB62FqFhqeak/export?format=csv"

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
            d = datetime.date.fromisoformat(str(dl).strip())
            if d < today:
                return True
        except ValueError:
            pass
    posted = item.get("posted")
    if not dl and posted:
        try:
            p = datetime.date.fromisoformat(str(posted).strip())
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


def fetch_google_sheet_csv():
    items = []
    try:
        req = urllib.request.Request(SHEET_CSV_URL, headers={"User-Agent": "SysInternRadar/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8")
        reader = csv.DictReader(io.StringIO(content))
        for row in reader:
            url = (row.get("url") or "").strip()
            title = (row.get("title") or "").strip()
            if not url or not title:
                continue
            skills_raw = (row.get("skills") or "").strip()
            skills = [s.strip() for s in skills_raw.split(",") if s.strip()] if skills_raw else ["Systems"]
            try:
                match_score = int(row.get("matchScore") or 90)
            except ValueError:
                match_score = 90
            items.append({
                "id": (row.get("id") or re.sub(r"[^a-z0-9]+", "-", title.lower())).strip("-"),
                "company": (row.get("company") or "").strip(),
                "title": title,
                "domain": (row.get("domain") or "Systems & Linux").strip(),
                "location": (row.get("location") or "Remote").strip(),
                "locationBucket": (row.get("locationBucket") or "Remote").strip(),
                "stipend": (row.get("stipend") or "Paid").strip(),
                "duration": (row.get("duration") or "Internship").strip(),
                "deadline": (row.get("deadline") or "").strip() or None,
                "posted": (row.get("posted") or "").strip() or None,
                "matchScore": match_score,
                "skills": skills,
                "summary": (row.get("summary") or "").strip(),
                "eligibility": (row.get("eligibility") or "").strip(),
                "url": url,
            })
        print(f"Fetched {len(items)} items from Google Sheet CSV")
    except Exception as exc:
        print(f"Google Sheet CSV fetch skipped (ensure Sheet is shared 'Anyone with link -> Viewer'): {exc}")
    return items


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

    sheet_items = fetch_google_sheet_csv()
    base = sheet_items if sheet_items else payload.get("items", [])

    merged = []
    seen_urls = set()
    for item in base + fetch_remotive(today):
        url = item.get("url")
        if not url or url in seen_urls or is_expired(item, today):
            continue
        merged.append(item)
        seen_urls.add(url)

    out = {
        "updatedAt": today.isoformat(),
        "items": merged
    }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"Updated internships.json: {len(merged)} active items as of {today.isoformat()}")


if __name__ == "__main__":
    main()

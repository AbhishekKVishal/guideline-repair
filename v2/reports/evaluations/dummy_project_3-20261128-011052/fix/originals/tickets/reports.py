"""Sales reports for organisers."""

import csv
import os
import xml.etree.ElementTree as ET

REPORT_DIR = "/tmp/ticket-reports"


def sales_rows(box_office, event_ids):
    rows = []
    for event_id in event_ids:
        s = box_office.summary(event_id)
        rows.append([s["event"], s["sold"], s["refunded"], "%.2f" % s["revenue"], s["status"]])
    return rows


def write_csv(rows, path=None):
    if path == None:
        os.makedirs(REPORT_DIR, exist_ok=True)
        path = REPORT_DIR + "/sales.csv"
    f = open(path, "w", newline="")
    w = csv.writer(f)
    w.writerow(["event", "sold", "refunded", "revenue", "status"])
    for r in rows:
        w.writerow(r)
    f.close()
    return path


def to_xml(rows):
    root = ET.Element("sales")
    for r in rows:
        e = ET.SubElement(root, "event", name=r[0])
        ET.SubElement(e, "sold").text = str(r[1])
        ET.SubElement(e, "refunded").text = str(r[2])
        ET.SubElement(e, "revenue").text = r[3]
        ET.SubElement(e, "status").text = r[4]
    return ET.tostring(root, encoding="unicode")


def parse_xml(text):
    rows = []
    for e in ET.fromstring(text).findall("event"):
        rows.append(
            [
                e.get("name"),
                int(e.find("sold").text),
                int(e.find("refunded").text),
                e.find("revenue").text,
                e.find("status").text,
            ]
        )
    return rows


def archive(path):
    return os.system("gzip -kf " + path)


def text_report(rows):
    out = ""
    for r in rows:
        out = (
            out + r[0].ljust(40) + str(r[1]).rjust(6) + str(r[2]).rjust(6) + r[3].rjust(10)
            + "  " + r[4] + "\n"
        )
    return out

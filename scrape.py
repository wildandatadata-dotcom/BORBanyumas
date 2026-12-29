import json
import re
import time
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

KELAS_LIST = ["VIP / VVIP", "Kelas 1", "Kelas 2", "Kelas 3", "Intensif", "Isolasi", "Lainnya"]

def klasifikasi_kelas(nama_ruang: str) -> str:
    teks = nama_ruang.upper()
    if any(k in teks for k in ["ICU", "NICU", "PICU", "HCU", "ICCU", "INTENSIF", "PERINA"]):
        return "Intensif"
    if any(k in teks for k in ["ISOLASI", "ISO"]):
        return "Isolasi"
    if any(k in teks for k in ["VVIP", "VIP", "SUITE", "PRESIDENT", "UTAMA", "EXECUTIVE"]):
        return "VIP / VVIP"
    if re.search(r"(KELAS|KLS)\s*(I\b|1\b)", teks):
        return "Kelas 1"
    if re.search(r"(KELAS|KLS)\s*(II\b|2\b)", teks):
        return "Kelas 2"
    if re.search(r"(KELAS|KLS)\s*(III\b|3\b)", teks):
        return "Kelas 3"
    return "Lainnya"

def ambil_daftar_rs() -> dict:
    url = "https://keslan.kemkes.go.id/app/siranap/rumah_sakit?jenis=2&propinsi=33prop&kabkota=3302"
    daftar_rs = {}
    resp = requests.get(url, headers=HEADERS, timeout=30, verify=False)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    for link in soup.find_all("a", href=True):
        match_kode = re.search(r"kode_rs=([A-Za-z0-9]+)", link["href"])
        if match_kode:
            kode_rs = match_kode.group(1)
            if kode_rs in daftar_rs:
                continue
            card = link.find_parent("div", class_="card")
            nama_rs = f"RS {kode_rs}"
            if card:
                judul = card.find(["h5", "h6", "strong"])
                if judul:
                    nama_rs = judul.get_text(" ", strip=True)
            daftar_rs[kode_rs] = nama_rs
    return daftar_rs

def main():
    daftar_rs = ambil_daftar_rs()
    if not daftar_rs:
        print("Daftar RS kosong, membatalkan update agar data lama aman.")
        return

    hasil_rs = []
    for kode_rs, nama_rs in daftar_rs.items():
        url = (
            f"https://keslan.kemkes.go.id/app/siranap/tempat_tidur"
            f"?kode_rs={kode_rs}&jenis=2&propinsi=33prop&kabkota=3302"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20, verify=False)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")

            per_kelas = {k: 0 for k in KELAS_LIST}
            total_tt = 0
            total_terisi = 0

            for card in soup.find_all("div", class_="card"):
                teks_card = card.get_text(" ", strip=True)
                if "Tempat Tidur" not in teks_card and "Kosong" not in teks_card:
                    continue

                judul_tag = card.find(["h5", "h6", "strong", "b"])
                nama_ruang = judul_tag.get_text(strip=True) if judul_tag else "Lainnya"

                match_tt = re.search(r"Tempat Tidur\s*[:\-]?\s*(\d+)", teks_card, re.I)
                match_kosong = re.search(r"Kosong\s*[:\-]?\s*(\d+)", teks_card, re.I)

                if match_tt and match_kosong:
                    tt = int(match_tt.group(1))
                    kosong = int(match_kosong.group(1))
                    terisi = max(tt - kosong, 0)

                    kelas = klasifikasi_kelas(nama_ruang)
                    per_kelas[kelas] += terisi
                    total_tt += tt
                    total_terisi += terisi

            if total_tt > 0:
                bor = round((total_terisi / total_tt) * 100, 1)
                hasil_rs.append({
                    "kode_rs": kode_rs,
                    "nama_rs": nama_rs,
                    "total_tt": total_tt,
                    "total_terisi": total_terisi,
                    "bor": bor,
                    "per_kelas": per_kelas
                })
            time.sleep(0.3)
        except Exception as e:
            print(f"Lewati {nama_rs}: {e}")

    # Hanya timpa data.json jika ada data valid
    if not hasil_rs:
        print("Tidak ada data TT yang berhasil diambil. Data lama dipertahankan.")
        return

    wib = timezone(timedelta(hours=7))
    output = {
        "updated_at": datetime.now(wib).strftime("%d %b %Y, %H:%M WIB"),
        "kelas_list": KELAS_LIST,
        "hospitals": sorted(hasil_rs, key=lambda x: x["total_terisi"], reverse=True)
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"Sukses update {len(hasil_rs)} RS.")

if __name__ == "__main__":
    main()

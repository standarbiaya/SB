"""Membaca tabel besaran pilihan KMK 296/2026 langsung dari teks PDF ke public/data/besaran.json.

Dipakai oleh Kalkulator Biaya, Peta Provinsi, dan tabel besaran terverifikasi. Setiap tabel
diperiksa ketat (38 provinsi, jumlah kolom angka) lalu dicek silang dengan baris hasil ekstraksi
terpisah di public/data/kandidat-indeks.json; status "cocok" berarti kedua pembacaan memberi angka
yang sama untuk halaman yang sama. Tabel luar negeri (US$) tidak ada di kandidat-indeks, sehingga dicek
dengan pembacaan kedua berbasis nomor baris (lihat luar_negeri()). Ini pemeriksaan otomatis, bukan
pengesahan resmi.

Jalankan:  python3 scripts/buat_besaran.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = ROOT / 'public/regulasi/indeks-kmk.json'
KANDIDAT = ROOT / 'public/data/kandidat-indeks.json'
OUT = ROOT / 'public/data/besaran.json'
PDF = '/regulasi/kmk-296-2026.pdf'

PROVINSI = ['Aceh', 'Sumatra Utara', 'Riau', 'Kepulauan Riau', 'Jambi', 'Sumatra Barat', 'Sumatra Selatan', 'Lampung',
            'Bengkulu', 'Bangka Belitung', 'Banten', 'Jawa Barat', 'DKI Jakarta', 'Jawa Tengah', 'DI Yogyakarta',
            'Jawa Timur', 'Bali', 'Nusa Tenggara Barat', 'Nusa Tenggara Timur', 'Kalimantan Barat', 'Kalimantan Tengah',
            'Kalimantan Selatan', 'Kalimantan Timur', 'Kalimantan Utara', 'Sulawesi Utara', 'Gorontalo', 'Sulawesi Barat',
            'Sulawesi Selatan', 'Sulawesi Tengah', 'Sulawesi Tenggara', 'Maluku', 'Maluku Utara', 'Papua', 'Papua Barat',
            'Papua Barat Daya', 'Papua Tengah', 'Papua Selatan', 'Papua Pegunungan']
RP = r'Rp[\d.]+'
PAPUA_BARU = ('Papua Barat Daya', 'Papua Tengah', 'Papua Selatan', 'Papua Pegunungan')


def key(name):
    """Kunci pembanding nama provinsi: tanpa spasi/titik, ejaan Sumatera disamakan."""
    k = re.sub(r'[\s.]', '', name.upper()).replace('SUMATERA', 'SUMATRA')
    return {'DKIJAKARTA': 'DKIJAKARTA', 'DIYOGYAKARTA': 'DIYOGYAKARTA'}.get(k, k)


PROV_KEY = {key(p): p for p in PROVINSI}


def rupiah(s):
    return int(s.replace('Rp', '').replace('.', ''))


def load_pages():
    return {p['page']: re.sub(r'\s+', ' ', p['text']) for p in json.loads(TEXT.read_text())['pages'] if p['doc'] == 'kmk296'}


def page_of(pages, first, last, needle):
    for pg in range(first, last + 1):
        if needle in pages.get(pg, ''):
            return pg
    return first


def per_provinsi(pages, first, last, prefix, satuan, ncol, kolom, judul, nomor, tidak_tercantum=()):
    """Tabel bernomor `prefix.N PROVINSI SATUAN RpA RpB ...` untuk ke-38 provinsi.

    `tidak_tercantum`: provinsi yang memang tidak ada di tabel KMK; dicatat dengan nilai null.
    """
    text = ' '.join(pages[p] for p in range(first, last + 1))
    pat = re.compile(rf'(?<![\d.]){re.escape(prefix)}\.(\d{{1,2}}) ([A-Z][A-Z .]+?) {satuan} ((?:{RP} ?){{{ncol}}})')
    rows = {}
    for m in pat.finditer(text):
        prov = PROV_KEY.get(key(m.group(2)))
        if prov is None:
            raise ValueError(f'{judul}: provinsi tidak dikenal "{m.group(2)}"')
        vals = [rupiah(v) for v in re.findall(RP, m.group(3))]
        rows.setdefault(prov, {'provinsi': prov, 'nilai': vals,
                               'halaman': page_of(pages, first, last, f'{prefix}.{m.group(1)} ')})
    missing = [p for p in PROVINSI if p not in rows and p not in tidak_tercantum]
    if missing:
        raise ValueError(f'{judul}: provinsi tidak terbaca: {missing}')
    for p in tidak_tercantum:
        if p in rows:
            raise ValueError(f'{judul}: {p} ternyata tercantum')
        rows[p] = {'provinsi': p, 'nilai': None, 'halaman': first, 'catatan': 'Tidak tercantum di KMK 296/2026'}
    return {'judul': judul, 'nomor': nomor, 'kolom': kolom, 'baris': [rows[p] for p in PROVINSI]}


def labeled(pages, page, items, judul, nomor, kolom):
    """Baris berlabel tetap: (kode, label, satuan). Angka pertama setelah kode diambil."""
    text = pages[page] + ' ' + pages.get(page + 1, '')
    rows = []
    for kode, label, satuan in items:
        m = re.search(rf'(?<![\d.]){re.escape(kode)} .*?({RP})', text)
        if not m:
            raise ValueError(f'{judul}: {kode} tidak terbaca')
        rows.append({'kode': kode, 'uraian': label, 'satuan': satuan, 'nilai': [rupiah(m.group(1))],
                     'halaman': page if kode in pages[page] else page + 1})
    return {'judul': judul, 'nomor': nomor, 'kolom': kolom, 'baris': rows}


def tiket(pages):
    text = ' '.join(pages[p] for p in range(81, 93))
    raw = [(m.group(1), m.group(2).split(), [rupiah(v) for v in m.group(3, 4)])
           for m in re.finditer(rf'(?<![\d.])6\.(\d{{1,3}}) ([A-Z][A-Z .\-/()]+?) ({RP}) ({RP})', text)]
    # nama kota bisa lebih dari satu kata: kota multi-kata dikenali dari tujuan rute JAKARTA (asalnya satu kata);
    # rute yang diawali kota multi-kata memakai nama itu sebagai asal, selain itu asal = kata pertama
    multi = {tuple(w[1:]) for _, w, _ in raw if w[0] == 'JAKARTA' and len(w) > 2}
    rows = []
    for no, words, vals in raw:
        k = max([len(m) for m in multi if tuple(words[:len(m)]) == m and len(words) > len(m)], default=1)
        rows.append({'asal': ' '.join(words[:k]).title(), 'tujuan': ' '.join(words[k:]).title(),
                     'nilai': vals, 'halaman': page_of(pages, 81, 92, f'6.{no} ')})
    if len(rows) < 100:
        raise ValueError(f'Tiket pesawat: hanya {len(rows)} rute terbaca')
    return {'judul': 'Tiket Pesawat Perjalanan Dinas Dalam Negeri Pergi Pulang (PP)', 'nomor': 'Lampiran II angka 6',
            'kolom': ['Bisnis', 'Ekonomi'], 'baris': rows}


def luar_negeri(pages, first, last, prefix, satuan, angka, ncol, judul, nomor, kolom, minimal):
    """Tabel luar negeri (US$) berkelompok kawasan: `prefix.K KAWASAN` lalu `prefix.K.N Nama [satuan] a b c ...`."""
    text = ' '.join(pages[p] for p in range(first, last + 1))
    kawasan = {m.group(1): m.group(2).strip().title() for m in
               re.finditer(rf'(?<![\d.]){prefix}\.(\d{{1,2}}) ([A-Z][A-Z ]+?) (?={prefix}\.\1\.1 )', text)}
    sat = f' {satuan}' if satuan else ''
    rows = []
    for m in re.finditer(rf'(?<![\d.]){prefix}\.(\d{{1,2}})\.(\d{{1,2}}) ([A-Z][A-Za-z .()\'\-]+?){sat} ((?:{angka} ){{{ncol - 1}}}{angka})(?= |$)', text):
        if m.group(1) not in kawasan:
            raise ValueError(f'{judul}: kawasan {m.group(1)} tidak terbaca')
        nilai = [int(v.replace(',', '')) for v in m.group(4).split()]
        rows.append({'uraian': m.group(3).strip(), 'kawasan': kawasan[m.group(1)], 'nilai': nilai,
                     'halaman': page_of(pages, first, last, f'{prefix}.{m.group(1)}.{m.group(2)} ')})
    if len(rows) < minimal:
        raise ValueError(f'{judul}: hanya {len(rows)} baris terbaca')
    kode = re.findall(rf'(?<![\d.]){prefix}\.\d{{1,2}}\.\d{{1,2}}(?= )', text)
    if len(kode) != len(rows):
        raise ValueError(f'{judul}: {len(kode)} nomor baris di teks, {len(rows)} terbaca')
    # Pembacaan kedua (kandidat-indeks tidak memuat tabel US$): potong teks per nomor baris,
    # ambil angka terakhir tiap potongan, lalu bandingkan dengan pembacaan utama.
    parts = re.split(rf'(?<![\d.])({prefix}\.\d{{1,2}}\.\d{{1,2}}) ', text)
    for row, seg in zip(rows, parts[2::2]):
        seg = re.split(r' - \d+ - | \d+\.\d+ [A-Z]{3}', seg)[0]
        row['cocok'] = [int(n.replace(',', '')) for n in re.findall(r'\d[\d,]*', seg)[-ncol:]] == row['nilai']
    return {'judul': judul, 'nomor': nomor, 'kolom': kolom, 'mata_uang': 'USD', 'baris': rows}


def cek_silang(tabel, kandidat):
    """Tandai tiap baris 'cocok' bila semua angkanya juga muncul di kandidat-indeks pada halaman yang sama."""
    by_page = {}
    for r in kandidat:
        if r['jenis'] == 'SBM':
            by_page.setdefault(r['halaman_pdf'], set()).add(int(r['besaran_rupiah']))
    total = cocok = 0
    for t in tabel.values():
        if t.get('mata_uang') == 'USD':  # sudah dicek dengan pembacaan kedua di luar_negeri()
            total += len(t['baris'])
            cocok += sum(1 for b in t['baris'] if b['cocok'])
            t['cocok'] = sum(1 for b in t['baris'] if b['cocok'])
            continue
        for b in t['baris']:
            if b['nilai'] is None:
                b['cocok'] = None
                continue
            ok = all(v in by_page.get(b['halaman'], set()) or v in by_page.get(b['halaman'] + 1, set()) for v in b['nilai'])
            b['cocok'] = ok
            total += 1
            cocok += ok
        t['cocok'] = sum(1 for b in t['baris'] if b['cocok'])
    return total, cocok


def main():
    pages = load_pages()
    tabel = {
        'uang_harian': per_provinsi(pages, 23, 23, '25.1', 'OH', 3, ['Luar Kota', 'Dalam Kota > 8 Jam', 'Diklat'],
                                    'Uang Harian Perjalanan Dinas Dalam Negeri', 'Lampiran I angka 25.1'),
        'representasi': labeled(pages, 24, [('25.2.1', 'Pejabat Negara/Wakil Menteri', 'OH'), ('25.2.2', 'Pejabat Eselon I', 'OH'),
                                            ('25.2.3', 'Pejabat Eselon II', 'OH')],
                                'Uang Representasi Perjalanan Dinas Dalam Negeri (luar kota)', 'Lampiran I angka 25.2', ['Luar Kota']),
        'penginapan': per_provinsi(pages, 28, 28, '27', 'OH', 4,
                                   ['Pejabat Negara/Wamen/Eselon I', 'Pejabat Negara Lainnya/Eselon II',
                                    'Eselon III/Golongan IV', 'Eselon IV/Golongan III, II, I'],
                                   'Penginapan Perjalanan Dinas Dalam Negeri', 'Lampiran I angka 27'),
        'transport_bandara': per_provinsi(pages, 80, 80, '5', 'Orang/Kali', 1, ['Sekali jalan'],
                                          'Transportasi dari/ke Terminal/Stasiun/Bandara/Pelabuhan', 'Lampiran II angka 5',
                                          tidak_tercantum=PAPUA_BARU),
        'tiket_pesawat': tiket(pages),
        'paket_rapat_menteri': per_provinsi(pages, 33, 33, '29.1.1', 'OP', 3, ['Halfday', 'Fullday', 'Fullboard'],
                                            'Paket Rapat Luar Kantor: Menteri/Wakil Menteri', 'Lampiran I angka 29.1.1'),
        'paket_rapat_eselon12': per_provinsi(pages, 33, 35, '29.1.2', 'OP', 3, ['Halfday', 'Fullday', 'Fullboard'],
                                             'Paket Rapat Luar Kantor: Eselon I dan II', 'Lampiran I angka 29.1.2'),
        'paket_rapat_eselon3': per_provinsi(pages, 34, 35, '29.1.3', 'OP', 3, ['Halfday', 'Fullday', 'Fullboard'],
                                            'Paket Rapat Luar Kantor: Eselon III ke bawah', 'Lampiran I angka 29.1.3'),
        'konsumsi_rapat': per_provinsi(pages, 48, 48, '36.2', 'Orang/Kali', 2, ['Makan', 'Kudapan'],
                                       'Konsumsi Rapat Biasa', 'Lampiran I angka 36.2'),
        'uang_harian_ln': luar_negeri(pages, 25, 27, '26', 'OH', r'\d+', 4, 'Uang Harian Perjalanan Dinas Luar Negeri',
                                      'Lampiran I angka 26', ['Golongan A', 'Golongan B', 'Golongan C', 'Golongan D'], 90),
        'tiket_ln': luar_negeri(pages, 89, 92, '7', '', r'\d{1,3}(?:,\d{3})?', 3,
                                'Tiket Pesawat Perjalanan Dinas Luar Negeri Pergi Pulang (PP) dari Jakarta',
                                'Lampiran II angka 7', ['Eksekutif', 'Bisnis', 'Ekonomi'], 80),
        'honorarium': labeled(pages, 6, [('9.1.1', 'Narasumber Menteri/Pejabat Negara/Wakil Menteri', 'OJ'),
                                         ('9.1.2', 'Narasumber Eselon I', 'OJ'), ('9.1.3', 'Narasumber Eselon II', 'OJ'),
                                         ('9.1.4', 'Narasumber Eselon III ke bawah', 'OJ'), ('9.2', 'Moderator', 'Orang/Kali'),
                                         ('9.3', 'Pembawa Acara', 'OK'), ('9.4.1', 'Panitia: Penanggung Jawab', 'OK'),
                                         ('9.4.2', 'Panitia: Ketua/Wakil Ketua', 'OK'), ('9.4.3', 'Panitia: Sekretaris', 'OK'),
                                         ('9.4.4', 'Panitia: Anggota', 'OK')],
                              'Honorarium Narasumber/Moderator/Pembawa Acara/Panitia', 'Lampiran I angka 9', ['Besaran']),
    }
    m = re.search(rf'36\.1 RAPAT KOORDINASI.*?({RP}) ({RP})', pages[48])
    tabel['konsumsi_rapat']['koordinasi'] = {'nilai': [rupiah(m.group(1)), rupiah(m.group(2))], 'halaman': 48}
    for k, t in tabel.items():
        t['sifat'] = 'dapat dilampaui' if t['nomor'].startswith('Lampiran II') else 'batas tertinggi'
        t['url'] = PDF
    total, cocok = cek_silang(tabel, json.loads(KANDIDAT.read_text())['rows'])
    OUT.write_text(json.dumps({'sumber': 'KMK 296/2026', 'provinsi': PROVINSI, 'tabel': tabel,
                               'cek_silang': {'baris': total, 'cocok': cocok}}, ensure_ascii=False, separators=(',', ':')))
    for k, t in tabel.items():
        print(f"{k:22} {len(t['baris']):4} baris  cocok {t['cocok']}")
    print('total', total, 'cocok', cocok)


if __name__ == '__main__':
    main()

import os
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------- Konfigurasi
DB_PATH = Path(__file__).parent / "kas.db"
IURAN_PER_MINGGU = 5000
JUMLAH_MINGGU = 4
PIN_BENDAHARA = os.environ.get("KAS_PIN", "bendahara123")  # ganti lewat env var
NAMA_BULAN = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

st.set_page_config(page_title="Kas Kelas", page_icon="💰", layout="wide")


def rupiah(n: int) -> str:
    return "Rp {:,.0f}".format(n).replace(",", ".")


# ------------------------------------------------------------------ Database
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS mahasiswa (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL UNIQUE
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS pembayaran (
                mahasiswa_id INTEGER NOT NULL,
                tahun INTEGER NOT NULL,
                bulan INTEGER NOT NULL,
                minggu INTEGER NOT NULL,
                lunas INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (mahasiswa_id, tahun, bulan, minggu),
                FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE
            )"""
        )


def daftar_mahasiswa() -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query("SELECT id, nama FROM mahasiswa ORDER BY nama COLLATE NOCASE", conn)


def tambah_mahasiswa(nama: str) -> bool:
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO mahasiswa (nama) VALUES (?)", (nama.strip(),))
        return True
    except sqlite3.IntegrityError:
        return False


def hapus_mahasiswa(mid: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM mahasiswa WHERE id = ?", (mid,))


def muat_pembayaran(tahun: int, bulan: int) -> pd.DataFrame:
    """DataFrame: id, Nama, Minggu 1..N (bool)."""
    mhs = daftar_mahasiswa()
    with get_conn() as conn:
        bayar = pd.read_sql_query(
            "SELECT mahasiswa_id, minggu, lunas FROM pembayaran WHERE tahun=? AND bulan=?",
            conn, params=(tahun, bulan),
        )
    status = {(r.mahasiswa_id, r.minggu): bool(r.lunas) for r in bayar.itertuples()}
    df = pd.DataFrame({"id": mhs["id"], "Nama": mhs["nama"]})
    for w in range(1, JUMLAH_MINGGU + 1):
        df[f"Minggu {w}"] = [status.get((mid, w), False) for mid in mhs["id"]]
    return df


def simpan_pembayaran(tahun: int, bulan: int, df: pd.DataFrame) -> None:
    rows = []
    for r in df.itertuples(index=False):
        for w in range(1, JUMLAH_MINGGU + 1):
            rows.append((int(r.id), tahun, bulan, w, int(bool(getattr(r, f"Minggu_{w}")))))
    with get_conn() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO pembayaran (mahasiswa_id, tahun, bulan, minggu, lunas) VALUES (?,?,?,?,?)",
            rows,
        )


def rekap_tahunan(tahun: int) -> pd.DataFrame:
    """Jumlah minggu lunas per mahasiswa per bulan."""
    mhs = daftar_mahasiswa()
    with get_conn() as conn:
        bayar = pd.read_sql_query(
            "SELECT mahasiswa_id, bulan, SUM(lunas) AS n FROM pembayaran WHERE tahun=? GROUP BY mahasiswa_id, bulan",
            conn, params=(tahun,),
        )
    df = pd.DataFrame({"Nama": mhs["nama"]}, index=mhs["id"])
    for i, nama in enumerate(NAMA_BULAN, start=1):
        s = bayar[bayar["bulan"] == i].set_index("mahasiswa_id")["n"]
        df[nama] = (s.reindex(mhs["id"]).fillna(0).astype(int) * IURAN_PER_MINGGU).values
    df["Total"] = df[NAMA_BULAN].sum(axis=1)
    return df.reset_index(drop=True)


# --------------------------------------------------------------------- Login
def cek_login() -> bool:
    if st.session_state.get("login"):
        return True
    st.title("💰 Kas Kelas")
    st.subheader("Login Bendahara")
    pin = st.text_input("PIN", type="password")
    if st.button("Masuk", type="primary"):
        if pin == PIN_BENDAHARA:
            st.session_state["login"] = True
            st.rerun()
        else:
            st.error("PIN salah.")
    return False


# ------------------------------------------------------------------- Halaman
def tab_pembayaran() -> None:
    sekarang = pd.Timestamp.now()
    c1, c2 = st.columns(2)
    tahun = c1.number_input("Tahun", 2020, 2100, int(sekarang.year), key="thn_bayar")
    bulan_nama = c2.selectbox("Bulan", NAMA_BULAN, index=int(sekarang.month) - 1, key="bln_bayar")
    bulan = NAMA_BULAN.index(bulan_nama) + 1

    df = muat_pembayaran(int(tahun), bulan)
    if df.empty:
        st.info("Belum ada mahasiswa. Tambahkan dulu di tab **Kelola Mahasiswa**.")
        return

    st.caption(f"Centang = lunas. Iuran {rupiah(IURAN_PER_MINGGU)} per minggu.")
    kolom_minggu = [f"Minggu {w}" for w in range(1, JUMLAH_MINGGU + 1)]
    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        column_order=["Nama"] + kolom_minggu,
        disabled=["Nama"],
        column_config={k: st.column_config.CheckboxColumn(k) for k in kolom_minggu},
        key=f"editor_{tahun}_{bulan}",
    )

    # Hitungan otomatis (live, dari hasil centang terbaru)
    jumlah_lunas = int(edited[kolom_minggu].sum().sum())
    terkumpul = jumlah_lunas * IURAN_PER_MINGGU
    target = len(edited) * JUMLAH_MINGGU * IURAN_PER_MINGGU
    m1, m2, m3 = st.columns(3)
    m1.metric("Terkumpul", rupiah(terkumpul))
    m2.metric("Belum dibayar", rupiah(target - terkumpul))
    m3.metric("Target bulan ini", rupiah(target))

    ringkas = pd.DataFrame({
        "Nama": edited["Nama"],
        "Minggu lunas": edited[kolom_minggu].sum(axis=1).astype(int),
        "Total bayar": edited[kolom_minggu].sum(axis=1).astype(int) * IURAN_PER_MINGGU,
    })
    ringkas["Total bayar"] = ringkas["Total bayar"].map(rupiah)
    with st.expander("Total per mahasiswa"):
        st.dataframe(ringkas, hide_index=True, use_container_width=True)

    if st.button("💾 Simpan", type="primary"):
        to_save = edited.rename(columns={k: k.replace(" ", "_") for k in kolom_minggu})
        simpan_pembayaran(int(tahun), bulan, to_save)
        st.success("Data tersimpan.")


def tab_mahasiswa() -> None:
    with st.form("form_tambah", clear_on_submit=True):
        nama = st.text_input("Nama mahasiswa")
        kirim = st.form_submit_button("Tambah", type="primary")
    if kirim:
        if not nama.strip():
            st.warning("Nama tidak boleh kosong.")
        elif tambah_mahasiswa(nama):
            st.success(f"{nama.strip()} ditambahkan.")
        else:
            st.error("Nama sudah ada.")

    mhs = daftar_mahasiswa()
    st.write(f"**Daftar mahasiswa ({len(mhs)})**")
    st.dataframe(mhs[["nama"]].rename(columns={"nama": "Nama"}), hide_index=True, use_container_width=True)

    if not mhs.empty:
        with st.expander("Hapus mahasiswa"):
            pilih = st.selectbox("Pilih nama", mhs["nama"])
            yakin = st.checkbox("Saya yakin, data pembayarannya ikut terhapus")
            if st.button("Hapus") and yakin:
                hapus_mahasiswa(int(mhs.loc[mhs["nama"] == pilih, "id"].iloc[0]))
                st.rerun()


def tab_rekap() -> None:
    tahun = st.number_input("Tahun", 2020, 2100, int(pd.Timestamp.now().year), key="thn_rekap")
    df = rekap_tahunan(int(tahun))
    if df.empty:
        st.info("Belum ada data.")
        return

    total_row = {"Nama": "TOTAL KAS"}
    total_row.update({c: int(df[c].sum()) for c in NAMA_BULAN + ["Total"]})
    tampil = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)

    st.metric(f"Total kas {int(tahun)}", rupiah(int(df["Total"].sum())))
    fmt = tampil.copy()
    for c in NAMA_BULAN + ["Total"]:
        fmt[c] = fmt[c].map(rupiah)
    st.dataframe(fmt, hide_index=True, use_container_width=True)

    st.write("**Kas terkumpul per bulan**")
    st.bar_chart(pd.Series({b: int(df[b].sum()) for b in NAMA_BULAN}))

    st.download_button(
        "⬇️ Unduh rekap (CSV)",
        tampil.to_csv(index=False).encode("utf-8"),
        file_name=f"rekap_kas_{int(tahun)}.csv",
        mime="text/csv",
    )


# ---------------------------------------------------------------------- Main
def main() -> None:
    init_db()
    if not cek_login():
        return

    st.title("💰 Kas Kelas")
    with st.sidebar:
        st.write("Login sebagai **Bendahara**")
        if st.button("Keluar"):
            st.session_state["login"] = False
            st.rerun()
        if DB_PATH.exists():
            st.download_button("⬇️ Backup database", DB_PATH.read_bytes(), file_name="kas_backup.db")

    t1, t2, t3 = st.tabs(["✅ Pembayaran", "👥 Kelola Mahasiswa", "📊 Rekap"])
    with t1:
        tab_pembayaran()
    with t2:
        tab_mahasiswa()
    with t3:
        tab_rekap()


main()

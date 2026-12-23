"""Audit Neon per eksekusi dan benchmark historis yang disimpan terpisah."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.components.charts import show_chart
from src.components.styles import (
    BORDER, DANGER, FONT, MUTED, PRIMARY, SECONDARY, SUCCESS, TEXT, WARNING, panel,
)
from src.database import queries
from src.database.connection import DatabaseError
from src.utils.formatters import (
    format_datetime_utc, format_decimal, format_duration, format_number, format_percentage,
)

_BENCHMARK_DIR = Path(__file__).resolve().parents[2] / "results" / "benchmarks"
_STATUS = {"SUCCESS": SUCCESS, "FAILED": DANGER, "RUNNING": WARNING}


def _bars(key, title, labels, series, *, decimals=0, suffix="", stacked=False):
    """Gunakan label eksplisit agar pembacaan tidak bergantung pada warna."""
    fig = go.Figure()
    for name, values, color in series:
        formatted = [
            format_decimal(x, decimals) + suffix if pd.notna(x) else "-" for x in values
        ]
        fig.add_bar(
            x=list(labels), y=list(values), name=name, marker_color=color, text=formatted,
            textposition="auto", cliponaxis=False,
            hovertemplate="<b>%{x}</b><br>" + name + " · %{text}<extra></extra>",
        )
    fig.update_layout(
        template="plotly_white", separators=",.", height=310, barcornerradius=4,
        barmode="stack" if stacked else "group", font=dict(family=FONT, color=TEXT, size=12),
        margin=dict(t=20, r=10, b=8, l=8), showlegend=len(series) > 1,
        legend=dict(orientation="h", yanchor="top", y=-0.2),
    )
    fig.update_xaxes(type="category", automargin=True, color=MUTED)
    fig.update_yaxes(rangemode="tozero", automargin=True, gridcolor=BORDER, color=MUTED,
                     ticksuffix=suffix, separatethousands=True)
    with panel(key, title, "bar_chart"):
        show_chart(fig, "monitor-" + key, title)


def _window(row):
    start = row["window_start_utc"].strftime("%d/%m/%Y")
    end = row["window_end_utc"].strftime("%d/%m/%Y")
    return f"{start} – {end}"


def _select_run(history):
    successful = history.loc[history.status == "SUCCESS"].sort_values(
        ["finished_at", "started_at"], ascending=False, na_position="last",
    )
    latest = successful.iloc[0] if not successful.empty else history.iloc[0]
    labels = {
        row.run_id: (
            f"{_window(row)} · {format_datetime_utc(row.started_at)} · "
            f"{row.status} · {row.run_id[:8]}"
        )
        for _, row in history.iterrows()
    }
    options = list(labels)
    return st.selectbox(
        "Eksekusi pipeline", options, index=options.index(latest.run_id),
        format_func=labels.__getitem__, key="qs_run",
        help="Periode data diikuti waktu eksekusi UTC, status, dan awalan ID. Batas akhir eksklusif.",
    )


def _history_table(history):
    frame = history.copy()
    for name in ("window_start_utc", "window_end_utc", "started_at", "finished_at"):
        frame[name] = frame[name].map(format_datetime_utc)
    for name in ("raw_count", "clean_count", "rejected_count", "duplicate_count"):
        frame[name] = frame[name].map(format_number)
    frame["execution_duration_sec"] = frame.execution_duration_sec.map(format_duration)
    frame["window_days"] = frame.window_days.map(lambda days: format_decimal(days, 2))
    frame["clean_rate"] = frame.clean_rate.map(format_percentage)
    frame["rejection_rate"] = frame.rejection_rate.map(format_percentage)
    st.dataframe(
        frame, hide_index=True, placeholder="-", alt="Riwayat setiap eksekusi pipeline dalam UTC.",
        column_config={
            "run_id": "ID eksekusi", "window_start_utc": "Awal UTC",
            "window_end_utc": "Akhir UTC (eksklusif)", "window_days": "Rentang (hari)",
            "raw_count": "Mentah", "clean_count": "Bersih", "rejected_count": "Ditolak",
            "duplicate_count": "Duplikat", "execution_duration_sec": "Durasi eksekusi",
            "status": "Status", "started_at": "Mulai", "finished_at": "Selesai",
            "clean_rate": "Persentase bersih", "rejection_rate": "Persentase ditolak",
        },
    )


def _quarantine(run, cumulative):
    run_id = run["run_id"]
    reasons = queries.get_quarantine_summary(run_id)
    violations = int(reasons.violations.sum()) if not reasons.empty else 0
    st.subheader("Karantina", anchor=False)
    with st.grid(3, min_column_width=190):
        st.metric("Baris dalam eksekusi ini", format_number(run["quarantine_count"]), border=True)
        st.metric("Pelanggaran dalam eksekusi ini", format_number(violations), border=True)
        st.metric("Baris seluruh eksekusi", format_number(cumulative), border=True)
    st.caption(
        "Satu baris dapat melanggar beberapa aturan. Setiap alasan yang dipisahkan tanda | "
        "dihitung sendiri. Jumlah kumulatif mencakup semua eksekusi, termasuk pemrosesan ulang."
    )
    if reasons.empty:
        st.info("Tidak ada alasan karantina pada eksekusi ini.")
        return
    _bars("reasons", "Pelanggaran per aturan", reasons.reason, [
        ("Pelanggaran", reasons.violations, WARNING),
    ])
    with st.expander("Lihat contoh karantina", key="qs_sample", on_change="rerun") as details:
        if details.open:
            sample = queries.get_quarantine_sample(run_id, limit=20).copy()
            sample["rejected_at"] = sample.rejected_at.map(format_datetime_utc)
            st.dataframe(
                sample, hide_index=True, placeholder="-",
                column_config={"quarantine_id": "ID karantina", "event_id": "ID kejadian",
                               "rejection_reason": "Alasan", "rejected_at": "Ditolak pada"},
                alt="Maksimal 20 baris karantina terbaru untuk eksekusi terpilih.",
            )


def _audit():
    summary = queries.get_pipeline_summary()
    with st.grid(4, min_column_width=170):
        for key, label in (
            ("total_runs", "Total eksekusi"), ("successful_runs", "Berhasil"),
            ("failed_runs", "Gagal"), ("running_runs", "Berjalan"),
        ):
            st.metric(label, format_number(summary[key]), border=True)
    history = queries.get_pipeline_history()
    if history.empty:
        st.info("Belum ada riwayat pipeline.")
        return
    selected = _select_run(history)
    detail = queries.get_pipeline_run_detail(selected)
    if detail.empty:
        st.info("Detail eksekusi ini tidak tersedia. Pilih eksekusi lain.")
        return
    run = detail.iloc[0]
    with panel("run", "Hasil eksekusi terpilih", "fact_check"):
        st.caption(f"ID {selected} · {run.status} · Durasi {format_duration(run.execution_duration_sec)}")
        with st.grid(3, min_column_width=180):
            for field, label in (
                ("raw_count", "Baris mentah"), ("clean_count", "Baris bersih"),
                ("rejected_count", "Baris ditolak"), ("duplicate_count", "Duplikat"),
            ):
                st.metric(label, format_number(run[field]))
            st.metric("Persentase bersih", format_percentage(run.clean_rate))
            st.metric("Persentase ditolak", format_percentage(run.rejection_rate))

    with panel("history", "Riwayat pipeline", "history"):
        _history_table(history)
    chronological = history.iloc[::-1]
    labels = [
        f"{row.started_at:%d/%m} · {row.run_id[:8]}" if pd.notna(row.started_at) else row.run_id[:8]
        for row in chronological.itertuples()
    ]
    with st.grid(2, min_column_width=350):
        _bars("volume", "Jumlah baris per eksekusi", labels, [
            ("Mentah", chronological.raw_count, PRIMARY), ("Bersih", chronological.clean_count, SECONDARY),
            ("Ditolak", chronological.rejected_count, DANGER),
        ])
        _bars("status", "Status seluruh eksekusi", list(_STATUS), [
            ("Eksekusi", history.status.value_counts().reindex(list(_STATUS), fill_value=0),
             list(_STATUS.values())),
        ])
    _bars("clean-rate", "Persentase bersih per eksekusi", labels, [
        ("Baris bersih", chronological.clean_rate, SECONDARY),
    ], decimals=2, suffix="%")
    _quarantine(run, summary["quarantine_total"])


@st.cache_data(ttl=300, max_entries=2, show_spinner=False)
def _read_benchmarks(directory: Path):
    cases = pd.concat([
        pd.read_csv(directory / "benchmark_12_days.csv"),
        pd.read_csv(directory / "benchmark_365_days.csv"),
    ], ignore_index=True)
    scaling = pd.read_csv(directory / "scalability_comparison.csv").set_index("metric")
    stages = pd.read_csv(directory / "bottleneck_analysis.csv")
    return cases, scaling, stages


def _benchmarks():
    st.subheader("Benchmark skalabilitas", anchor=False)
    st.caption(
        "Eksperimen historis dari CSV. Durasi benchmark mencakup seluruh ETL pengujian. "
        "Durasi audit tahunan hanya mengukur pemuatan permanen ke Neon."
    )
    try:
        cases, scaling, stages = _read_benchmarks(_BENCHMARK_DIR)
        if cases.empty or scaling.empty or stages.empty:
            raise ValueError
        labels = [f"{format_number(days)} hari" for days in cases.duration_days]
        longest = [
            stages.loc[stages[f"percentage_{days}"].idxmax(), "stage"] for days in cases.duration_days
        ]
        ratios = scaling.loc[["Raw Records", "Throughput (records/sec)"], "growth_ratio"]
        with st.grid(2, min_column_width=230):
            st.metric("Rasio volume data", format_decimal(ratios.iloc[0]) + "×", border=True)
            st.metric("Rasio laju pemrosesan", format_decimal(ratios.iloc[1]) + "×", border=True)
        with st.grid(2, min_column_width=350):
            _bars("bench-counts", "Volume data pengujian", labels, [
                ("Mentah", cases.raw_count, PRIMARY), ("Bersih", cases.clean_count, SECONDARY),
                ("Ditolak", cases.rejected_count, DANGER),
            ])
            _bars("bench-time", "Durasi tahap ETL (detik)", labels, [
                ("Extract", cases.extract_sec, PRIMARY), ("Transform", cases.transform_sec, SECONDARY),
                ("Load", cases.load_sec, WARNING),
            ], decimals=3, stacked=True)
            _bars("bench-throughput", "Laju pemrosesan (baris/detik)", labels, [
                ("Baris per detik", cases.throughput_records_sec, PRIMARY),
            ], decimals=3)
            _bars("bench-memory", "Memori puncak (MiB)", labels, [
                ("Memori", cases.peak_memory_mb, SECONDARY),
            ], decimals=2)
        _bars("bench-bottleneck", "Proporsi waktu per tahap", stages.stage, [
            (labels[0], stages.percentage_12, PRIMARY), (labels[1], stages.percentage_365, SECONDARY),
        ], decimals=2, suffix="%")
        for label, duration, stage in zip(labels, cases.total_duration_sec, longest):
            st.caption(f"{label} · Total ETL {format_duration(duration)} · Tahap terlama {stage}.")
    except (OSError, ValueError, KeyError, IndexError, pd.errors.ParserError):
        st.info("Data benchmark historis tidak ditemukan atau belum lengkap di results/benchmarks.")


def render(filters: dict) -> None:
    """Audit memiliki pilihan run sendiri dan mengabaikan filter gempa."""
    st.title("Pipeline Monitoring", anchor=False)
    st.caption("Audit pemuatan data ke Neon · Waktu UTC · Filter gempa tidak berlaku di sini.")
    try:
        _audit()
    except DatabaseError as exc:
        st.error(str(exc))
    st.divider()
    _benchmarks()

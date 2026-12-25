"""시드의 내용과 운영자의 가져오기(storage.md 4.5절, 4.6절)."""

import json
import re
import shutil
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from kiwoom_agent.core.errors import (
    ConfigError,
    ContractError,
    LedgerUnavailableError,
    SchemaMismatchError,
)
from kiwoom_agent.core.ids import SystemIdFactory
from kiwoom_agent.core.models_market import FeeRate, TaxRate
from kiwoom_agent.core.settings import TraderSettings
from kiwoom_agent.storage import migrate as migrate_module
from kiwoom_agent.storage.migrate import (
    ImportReport,
    import_reference,
    load_seeds,
    migrate,
    read_universe_seed,
)

NOW = datetime(2026, 12, 22, 23, 0, tzinfo=UTC)
NOW_TEXT = "2026-12-22T23:00:00.000000Z"
LATER = NOW + timedelta(days=1)
LATER_TEXT = "2026-12-23T23:00:00.000000Z"
ACTOR = "cli:operator"

type Document = dict[str, Any]
type Change = Callable[[Document], object]


class StubWall:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def wall_now(self) -> datetime:
        return self.now

    def wall_monotonic(self) -> float:
        return 0.0


def run(settings: TraderSettings, now: datetime = NOW) -> dict[str, int]:
    return dict(migrate(settings, wall=StubWall(now), ids=SystemIdFactory()).seeded)


@pytest.fixture
def settings(tmp_path: Path) -> TraderSettings:
    """시드까지 실은 원장의 설정."""
    data = {"KIWOOM_ENV": "sim", "DATA_DIR": str(tmp_path / "data")}
    settings = TraderSettings.from_mapping({**data, "SQLITE_BUSY_TIMEOUT_MS": "0"})
    run(settings)
    return settings


@pytest.fixture
def package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """고쳐 쓸 수 있는 패키지 데이터(`migrations/`, `seeds/`)의 사본."""
    source = Path(migrate_module.__file__).parent
    root = tmp_path / "package"
    for name in ("migrations", "seeds"):
        shutil.copytree(source / name, root / name)
    monkeypatch.setattr(migrate_module, "_data_root", lambda: root)
    return root


def rows(settings: TraderSettings, sql: str) -> list[dict[str, Any]]:
    with closing(sqlite3.connect(settings.ledger_path)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql)]


def alter(settings: TraderSettings, sql: str) -> None:
    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as conn:
        assert conn.execute(sql).rowcount == 1


def reference_data(settings: TraderSettings) -> dict[str, list[dict[str, Any]]]:
    tables = ("market_calendar_years", "market_days", "fee_schedules", "tax_schedules")
    return {table: rows(settings, f"SELECT * FROM {table} ORDER BY 1") for table in tables}


def seed(name: str) -> Document:
    path = Path(migrate_module.__file__).parent / "seeds" / name
    return dict(json.loads(path.read_text(encoding="utf-8")))


def edit_seed(package: Path, name: str, change: Change) -> None:
    document = seed(name)
    change(document)
    text = json.dumps(document, ensure_ascii=False)
    (package / "seeds" / name).write_text(text, encoding="utf-8")


def load(settings: TraderSettings, path: Path, now: datetime = LATER) -> ImportReport:
    return import_reference(settings, path, wall=StubWall(now), actor=ACTOR)


@pytest.fixture
def write(tmp_path: Path) -> Callable[..., Path]:
    """시드 파일을 조금 고친 가져오기 파일을 만든다. 운영자가 실제로 하는 일이다."""

    def make(name: str, change: Change = lambda document: None, *, as_: str = "in.json") -> Path:
        document = seed(name)
        change(document)
        path = tmp_path / as_
        path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
        return path

    return make


# --------------------------------------------------------------------------- 캘린더 시드


def test_calendar_counts(settings: TraderSettings) -> None:
    days = rows(settings, "SELECT * FROM market_days ORDER BY date")

    dates = [date.fromisoformat(day["date"]) for day in days]
    assert dates == [date(2026, 1, 1) + timedelta(days=n) for n in range(730)]  # 빈 날짜가 없다
    opened = [day["year"] for day in days if day["is_open"]]
    assert (opened.count(2026), opened.count(2027)) == (244, 245)
    assert {(day["source"], day["updated_by"], day["updated_at"]) for day in days} == {
        ("seed", "migrate", NOW_TEXT)
    }
    assert max(day["date"] for day in days if day["is_open"] and day["year"] == 2026) == (
        "2026-12-30"
    )


@pytest.mark.parametrize(
    ("day", "kind", "hours"),
    [
        ("2026-01-02", "late_open", ("10:00", "15:30")),
        ("2026-06-03", "holiday", None),
        ("2026-11-19", "special", ("10:00", "16:30")),
        ("2026-12-23", "normal", ("09:00", "15:30")),
        ("2026-12-25", "holiday", None),
        ("2026-12-26", "weekend", None),
        ("2026-12-31", "year_end_closed", None),
        ("2027-01-01", "holiday", None),
        ("2027-01-04", "late_open", ("10:00", "15:30")),
        ("2027-12-31", "year_end_closed", None),
    ],
)
def test_calendar_fixed_dates(
    settings: TraderSettings, day: str, kind: str, hours: tuple[str, str] | None
) -> None:
    (row,) = rows(settings, f"SELECT * FROM market_days WHERE date = '{day}'")

    assert (row["kind"], bool(row["is_open"])) == (kind, hours is not None)
    assert (row["open_time"], row["close_time"]) == (hours or (None, None))


def test_year_rows(settings: TraderSettings) -> None:
    source = "seed:krx_calendar.json"
    assert rows(settings, "SELECT * FROM market_calendar_years ORDER BY year") == [
        {
            "year": 2026,
            "status": "final",
            "source": source,
            "verified_on": "2026-12-22",
            "updated_at": NOW_TEXT,
        },
        {
            "year": 2027,
            "status": "projected",
            "source": source,
            "verified_on": None,
            "updated_at": NOW_TEXT,
        },
    ]


# --------------------------------------------------------------------------- 수수료와 세율 시드


def test_fee_and_tax_rows(settings: TraderSettings) -> None:
    def models(model: type[FeeRate] | type[TaxRate], table: str) -> list[Any]:
        stored = rows(settings, f"SELECT * FROM {table}")
        return [
            model.model_validate({k: row[k] for k in row if k not in {"id", "created_at"}})
            for row in stored
        ]

    fees = models(FeeRate, "fee_schedules")
    assert len(fees) == 9
    assert {(fee.side, fee.rounding, fee.round_unit, fee.min_fee_krw) for fee in fees} == {
        (None, "floor", 10, 0)
    }
    assert {fee.env.value: fee.rate for fee in fees} == {
        "sim": Decimal("0.0035"),
        "mock": Decimal("0.0035"),
        "prod": Decimal("0.00015"),
    }
    taxes = models(TaxRate, "tax_schedules")
    assert len(taxes) == 18
    assert {(tax.instrument_class.value, tax.rate) for tax in taxes} == {
        ("STOCK", Decimal("0.0020")),
        ("ETF", Decimal(0)),
        ("ETN", Decimal(0)),
    }

    def taxed_on(day: date) -> set[str]:
        """그날 매도세 행이 여섯(시장 둘 × 분류 셋) 모두 유효한 환경."""
        valid = [
            tax.env.value
            for tax in taxes
            if tax.effective_from <= day and (tax.effective_to is None or day <= tax.effective_to)
        ]
        return {env for env in valid if valid.count(env) == 6}

    assert taxed_on(date(2026, 12, 23)) == {"sim", "mock", "prod"}
    # 2027년 세율은 확정 전이라 일부러 없다. 비용 계산이 그 사실을 알고 매일 경고한다(F24).
    assert taxed_on(date(2027, 1, 4)) == {"sim"}


# --------------------------------------------------------------------------- 다시 싣기


def test_new_release_corrects_only_what_changed(settings: TraderSettings, package: Path) -> None:
    before = reference_data(settings)

    def confirm_2027(document: Document) -> None:
        year = document["years"][1]
        year.update(status="final", verified_on="2026-12-28")
        year["closed"] = [day for day in year["closed"] if day["date"] != "2027-05-03"]
        year["closed"][0]["note"] = "새해 첫날"

    edit_seed(package, "krx_calendar.json", confirm_2027)
    seeded = run(settings, LATER)

    assert (seeded["market_calendar_years"], seeded["market_days"]) == (1, 2)
    after = reference_data(settings)
    changed = [
        new
        for table in ("market_calendar_years", "market_days")
        for old, new in zip(before[table], after[table], strict=True)
        if old != new
    ]
    assert [row.get("date", row["year"]) for row in changed] == [2027, "2027-01-01", "2027-05-03"]
    assert (changed[0]["status"], changed[0]["verified_on"]) == ("final", "2026-12-28")
    assert (changed[1]["kind"], changed[1]["note"]) == ("holiday", "새해 첫날")
    assert (changed[2]["kind"], changed[2]["open_time"]) == ("normal", "09:00")
    assert {row["updated_at"] for row in changed} == {LATER_TEXT}


def test_seed_does_not_overwrite_operator_day(settings: TraderSettings, package: Path) -> None:
    """임시 공휴일을 `calendar.set_day`로 고친 뒤에 새 버전을 올린 경우."""
    alter(
        settings,
        "UPDATE market_days SET is_open = 0, kind = 'holiday', open_time = NULL, close_time = NULL,"
        " source = 'operator', updated_by = 'telegram:1' WHERE date = '2026-12-28'",
    )
    edited = rows(settings, "SELECT * FROM market_days WHERE date = '2026-12-28'")
    before = reference_data(settings)

    assert run(settings)["market_days"] == 0
    assert reference_data(settings) == before

    # 그 해의 시드가 바뀌어도 운영자가 고친 날은 그대로다. 시각이 따로 적힌 날(해마다 둘)도 같다.
    edit_seed(package, "krx_calendar.json", lambda d: d["defaults"].update(close_time="15:20"))
    assert run(settings)["market_days"] == (244 - 2 - 1) + (245 - 2)
    assert rows(settings, "SELECT * FROM market_days WHERE date = '2026-12-28'") == edited


def test_seed_does_not_overwrite_operator_year(
    settings: TraderSettings, package: Path, write: Callable[..., Path]
) -> None:
    load(settings, write("krx_calendar.json", as_="krx.json"))
    before = reference_data(settings)

    def close_a_day(document: Document) -> None:
        for year in document["years"]:
            year["status"] = "projected"
            year["closed"].append({"date": f"{year['year']}-06-10", "kind": "holiday"})

    edit_seed(package, "krx_calendar.json", close_a_day)

    assert set(run(settings).values()) == {0}
    assert reference_data(settings) == before


@pytest.mark.parametrize(
    ("name", "change", "reason"),
    [
        ("krx_calendar.json", lambda d: d["years"][0].pop("closed"), "years[0].closed"),
        ("krx_calendar.json", lambda d: d.update(kind="fee_tax"), "kind"),
        ("fee_tax.json", lambda d: d["fees"][0].update(rate=0.0035), "fees[0].rate"),
        ("fee_tax.json", lambda d: d["taxes"].append(d["taxes"][0]), "taxes[18]"),
    ],
)
def test_broken_seed_file_is_a_program_error(
    settings: TraderSettings, package: Path, name: str, change: Change, reason: str
) -> None:
    before = reference_data(settings)
    edit_seed(package, name, change)

    with pytest.raises(ContractError, match=re.escape(name)) as caught:
        run(settings)

    assert reason in str(caught.value)
    assert reference_data(settings) == before


def test_load_seeds_leaves_the_transaction_to_the_caller(settings: TraderSettings) -> None:
    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM market_days WHERE year = 2027")
        assert load_seeds(conn, now_text=LATER_TEXT)["market_days"] == 365
        assert conn.in_transaction
        conn.execute("ROLLBACK")

    assert {row["updated_at"] for row in reference_data(settings)["market_days"]} == {NOW_TEXT}


def test_row_the_schema_refuses_is_a_program_error(settings: TraderSettings) -> None:
    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM market_days WHERE year = 2027")
        with pytest.raises(ContractError, match="SQLITE_CONSTRAINT_CHECK"):
            load_seeds(conn, now_text="2026-12-23")


# --------------------------------------------------------------------------- 캘린더 가져오기


def only_2027(document: Document) -> None:
    """KRX 공고를 반영한 2027년 파일: 하루가 휴장에서 풀리고 새 휴장일이 하나 생겼다."""
    year = document["years"].pop()
    year.update(status="final", verified_on="2026-12-30", source="무엇을 적든 가져온 쪽이 출처다")
    year["closed"] = [day for day in year["closed"] if day["date"] != "2027-05-03"]
    year["closed"].append({"date": "2027-06-01", "kind": "holiday", "note": "임시 공휴일"})
    document["years"] = [year]


def test_import_calendar_replaces_the_year(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    alter(settings, "UPDATE market_days SET source = 'operator' WHERE date = '2027-03-02'")
    before = reference_data(settings)

    report = load(settings, write("krx_calendar.json", only_2027, as_="krx-2027.json"))

    assert report == ImportReport(kind="krx_calendar", years=(2027,), days=365, fees=0, taxes=0)
    after = reference_data(settings)
    assert after["market_calendar_years"] == [
        before["market_calendar_years"][0],
        {
            "year": 2027,
            "status": "final",
            "source": "operator:krx-2027.json",
            "verified_on": "2026-12-30",
            "updated_at": LATER_TEXT,
        },
    ]
    assert after["market_days"][:365] == before["market_days"][:365]  # 파일에 없는 해는 그대로
    imported = after["market_days"][365:]
    assert len(imported) == 365
    assert {(day["source"], day["updated_by"], day["updated_at"]) for day in imported} == {
        ("operator", ACTOR, LATER_TEXT)
    }
    kinds = {day["date"]: day["kind"] for day in imported}
    assert (kinds["2027-05-03"], kinds["2027-06-01"]) == ("normal", "holiday")
    assert sum(day["is_open"] for day in imported) == 245


@pytest.mark.parametrize(
    ("change", "problems"),
    [
        (
            lambda d: d["years"][0]["closed"][0].update(date="2026-01-03"),
            ["years[0].closed[0](2026-01-03): 주말은 closed에 적지 않는다"],
        ),
        (
            lambda d: d["years"][0]["closed"][0].update(date="2027-01-01"),
            ["years[0].closed[0](2027-01-01): 2026년의 날짜가 아니다"],
        ),
        (
            lambda d: d["years"][0]["special"][0].update(date="2026-12-25"),
            ["years[0].special[0](2026-12-25): 같은 날짜가 두 번 나온다"],
        ),
        (
            lambda d: d["years"][0]["closed"].append({"date": "2026-12-25", "kind": "holiday"}),
            ["years[0].closed[17](2026-12-25): 같은 날짜가 두 번 나온다"],
        ),
        (
            lambda d: d["years"].append(d["years"][0]),
            ["years[2]: 앞의 행과 키가 같다"],
        ),
        (lambda d: d["years"].clear(), ["years: 비어 있다"]),
        (lambda d: d["years"][1].pop("closed"), ["years[1].closed: 필수 항목이 없다"]),
        (lambda d: d["years"][1].pop("special"), ["years[1].special: 필수 항목이 없다"]),
        (lambda d: d["years"][1].update(close=[]), ["years[1].close: 모르는 항목이다"]),
        (
            lambda d: d["years"][0]["closed"][0].update(kind="weekend"),
            ["years[0].closed[0].kind: 허용된 값이 아니다(허용: 'holiday' or 'year_end_closed')"],
        ),
        (
            lambda d: d["years"][0]["special"][1].update(open_time="17:00"),
            ["years[0].special[1]: 개장 시각이 폐장 시각보다 빨라야 한다"],
        ),
        (
            lambda d: d["years"][0]["special"][1].update(open_time="9:00"),
            ["years[0].special[1].open_time: 형식이 틀렸다(시각은 HH:MM, 종목은 코드 6자)"],
        ),
        (
            lambda d: d["years"][0]["closed"][0].update(note="가" * 201),
            ["years[0].closed[0].note: 200자를 넘는다"],
        ),
        (
            lambda d: d["years"][0]["closed"][0].update(date=20260101),
            ["years[0].closed[0].date: YYYY-MM-DD 날짜가 아니다"],
        ),
        (
            lambda d: d["years"][0]["closed"][0].update(date="2026-01-01T00:00:00"),
            [
                "years[0].closed[0].date: 표기가 규칙과 다르다"
                "(비율은 10진 문자열, 날짜는 YYYY-MM-DD, 단위와 금액은 정수)"
            ],
        ),
        (lambda d: d.update(format=2), ["format: 허용된 값이 아니다(허용: 1)"]),
        (
            lambda d: (
                d["years"][0]["closed"][0].update(date="2026-01-03"),
                d["years"][1]["closed"][0].update(date="2026-01-01"),
                d["years"][1]["special"][0].update(date="2027-12-27"),
            ),
            [
                "years[0].closed[0](2026-01-03): 주말은 closed에 적지 않는다",
                "years[1].closed[0](2026-01-01): 2027년의 날짜가 아니다",
                "years[1].special[0](2027-12-27): 같은 날짜가 두 번 나온다",
            ],
        ),
    ],
)
def test_import_refuses_a_bad_calendar(
    settings: TraderSettings, write: Callable[..., Path], change: Change, problems: list[str]
) -> None:
    before = reference_data(settings)

    with pytest.raises(ConfigError, match=rf"in\.json.*{len(problems)}건") as caught:
        load(settings, write("krx_calendar.json", change))

    assert list(caught.value.problems) == problems
    assert reference_data(settings) == before


def test_weekend_session_can_be_declared(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    """주말 휴장은 적지 않아도 되지만 주말 개장은 `special`로 적을 수 있어야 한다."""
    session = {"open_time": "10:00", "close_time": "12:00", "kind": "special"}
    saturday = {"date": "2026-12-26", **session}
    load(settings, write("krx_calendar.json", lambda d: d["years"][0]["special"].append(saturday)))

    columns = "is_open, open_time, close_time, kind"
    (day,) = rows(settings, f"SELECT {columns} FROM market_days WHERE date = '2026-12-26'")
    assert day == {"is_open": 1, **session}


# --------------------------------------------------------------------------- 요율 가져오기


def test_import_fee_tax_upserts(settings: TraderSettings, write: Callable[..., Path]) -> None:
    def confirmed(document: Document) -> None:
        fee = next(row for row in document["fees"] if row["env"] == "prod")
        tax = next(row for row in document["taxes"] if row["env"] == "prod")
        document["fees"] = [{**fee, "rate": "0.00014", "confidence": "verified"}]
        document["taxes"] = [
            {**tax, "confidence": "verified"},
            {**tax, "rate": "0.0018", "effective_from": "2027-01-01", "effective_to": "2027-12-31"},
        ]

    before = reference_data(settings)
    path = write("fee_tax.json", confirmed)
    report = load(settings, path)

    assert report == ImportReport(kind="fee_tax", years=(), days=0, fees=1, taxes=2)
    after = reference_data(settings)
    # 시드 수수료는 남고 운영자 행이 더해진다. 어느 쪽을 쓸지는 비용 계산이 정한다.
    assert after["fee_schedules"][:9] == before["fee_schedules"]
    (fee,) = after["fee_schedules"][9:]
    assert (fee["env"], fee["rate"], fee["source"]) == ("prod", "0.00014", "operator")
    # 세율은 같은 시작일의 시드 행을 대신한다.
    changed = [row for row in after["tax_schedules"] if row not in before["tax_schedules"]]
    assert [(row["rate"], row["effective_from"], row["source"]) for row in changed] == [
        ("0.0020", "2026-01-01", "operator"),
        ("0.0018", "2027-01-01", "operator"),
    ]
    assert len(after["tax_schedules"]) == 19
    assert {row["created_at"] for row in [fee, *changed]} == {LATER_TEXT}

    load(settings, path)
    assert reference_data(settings) == after  # 같은 파일을 다시 가져와도 행이 늘지 않는다
    assert set(run(settings).values()) == {0}
    assert reference_data(settings) == after  # 다음 migrate가 시드로 되돌리지 않는다


KEY_COLUMNS = {"env", "market", "instrument_class", "side", "effective_from", "source"}


def test_corrected_rates_replace_the_whole_row(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    """잘못 가져온 요율을 고쳐 다시 가져온다. 한 칸이라도 옛 값이 남으면 비용과 손익이 틀린다."""
    load(settings, write("fee_tax.json"))
    fee = {
        "env": "sim",
        "instrument_class": "STOCK",
        "side": None,
        "rate": "0.0099",
        "rounding": "ceil",
        "round_unit": 1,
        "min_fee_krw": 100,
        "effective_from": "2026-01-01",
        "effective_to": "2026-06-30",
        "source": "operator",
        "confidence": "measured",
    }
    tax = {
        "env": "sim",
        "market": "KOSPI",
        "instrument_class": "STOCK",
        "rate": "0.0018",
        "round_unit": 10,
        "effective_from": "2026-01-01",
        "effective_to": "2026-06-30",
        "source": "operator",
        "confidence": "recall",
    }
    before = reference_data(settings)

    path = write("fee_tax.json", lambda d: d.update(fees=[fee], taxes=[tax]))
    load(settings, path, LATER + timedelta(days=1))

    after = reference_data(settings)
    for table, row in (("fee_schedules", fee), ("tax_schedules", tax)):
        pairs = zip(before[table], after[table], strict=True)  # 행이 늘거나 줄지 않는다
        ((old, new),) = [(old, new) for old, new in pairs if old != new]
        assert new == {"id": old["id"], **row, "created_at": "2026-12-24T23:00:00.000000Z"}
        assert {name for name in row if old[name] == new[name]} == row.keys() & KEY_COLUMNS


NOTATION = "표기가 규칙과 다르다(비율은 10진 문자열, 날짜는 YYYY-MM-DD, 단위와 금액은 정수)"
PERCENT = "1% 이상이다. 퍼센트가 아니라 비율로 적는다(0.35%는 0.0035)"


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (
            lambda d: d["fees"][0].update(rate=0.0035),
            "fees[0].rate: 비율은 float/bool이 아니라 Decimal·정수·10진 문자열로 준다",
        ),
        (lambda d: d["fees"][0].update(rate=0), f"fees[0].rate: {NOTATION}"),
        (lambda d: d["fees"][0].update(rate="35e-4"), f"fees[0].rate: {NOTATION}"),
        (lambda d: d["fees"][0].update(rate="0.35%"), "fees[0].rate: 10진 문자열이 아니다"),
        (lambda d: d["fees"][0].update(rate="35"), "fees[0].rate: 1보다 작아야 한다"),
        (lambda d: d["fees"][0].update(rate="0.35"), f"fees[0].rate: {PERCENT}"),
        (lambda d: d["fees"][0].update(rate="0.01"), f"fees[0].rate: {PERCENT}"),
        (lambda d: d["taxes"][1].update(rate="0.2"), f"taxes[1].rate: {PERCENT}"),
        (lambda d: d["fees"][0].update(rate="-0.0035"), "fees[0].rate: 0 이상이어야 한다"),
        (lambda d: d["fees"][0].update(round_unit="10"), f"fees[0].round_unit: {NOTATION}"),
        (lambda d: d["fees"][0].update(round_unit=True), f"fees[0].round_unit: {NOTATION}"),
        (lambda d: d["fees"][0].update(round_unit=2**63), "fees[0].round_unit: 너무 큰 수다"),
        (lambda d: d["fees"][0].update(min_fee_krw=2**63), "fees[0].min_fee_krw: 너무 큰 수다"),
        (lambda d: d["fees"][0].update(min_fee_krw=True), "fees[0].min_fee_krw: 정수가 아니다"),
        (
            lambda d: d["fees"][0].update(env="real"),
            "fees[0].env: 허용된 값이 아니다(허용: 'sim', 'mock' or 'prod')",
        ),
        (lambda d: d["fees"][0].update(memo=""), "fees[0].memo: 모르는 항목이다"),
        (lambda d: d["fees"].append(d["fees"][0]), "fees[9]: 앞의 행과 키가 같다"),
        (lambda d: d["taxes"].append(d["taxes"][0]), "taxes[18]: 앞의 행과 키가 같다"),
        (
            lambda d: d["taxes"][0].update(effective_to="2025-12-31"),
            "taxes[0]: 유효 기간이 뒤집혔다",
        ),
        (
            lambda d: d["taxes"][0].update(effective_from="20260101"),
            "taxes[0].effective_from: YYYY-MM-DD 날짜가 아니다",
        ),
        (lambda d: (d.pop("fees"), d.pop("taxes")), "fees, taxes: 둘 다 비어 있다"),
    ],
)
def test_import_refuses_bad_rates(
    settings: TraderSettings, write: Callable[..., Path], change: Change, problem: str
) -> None:
    before = reference_data(settings)

    with pytest.raises(ConfigError) as caught:
        load(settings, write("fee_tax.json", change))

    assert caught.value.problems == (problem,)
    assert reference_data(settings) == before


# --------------------------------------------------------------------------- 가져오기의 공통 규칙


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (None, "파일을 UTF-8로 읽을 수 없다(FileNotFoundError)"),
        ('{"kind": "수수료"}'.encode("cp949"), "파일을 UTF-8로 읽을 수 없다(UnicodeDecodeError)"),
        (b"", "1번째 줄: JSON이 아니다"),
        (b'{\n  "format": 1,\n  oops\n}', "3번째 줄: JSON이 아니다"),
        (b"[]", "파일: JSON 객체가 아니다"),
        (b"{}", "kind: krx_calendar 또는 fee_tax여야 한다"),
        (b'{"format": 1, "kind": "universe_seed"}', "kind: krx_calendar 또는 fee_tax여야 한다"),
        (b'{"kind": "fee_tax", "fees": [], "fees": []}', "같은 항목이 두 번 있다(fees)"),
        (b'{"kind": ' + b"9" * 5000 + b"}", "파일: 너무 긴 수나 너무 깊은 묶음이 있다"),
        (b"[" * 200_000, "파일: 너무 긴 수나 너무 깊은 묶음이 있다"),
    ],
)
def test_import_refuses_unreadable_files(
    tmp_path: Path, settings: TraderSettings, content: bytes | None, problem: str
) -> None:
    path = tmp_path / "in.json"
    if content is not None:
        path.write_bytes(content)

    with pytest.raises(ConfigError, match=r"in\.json") as caught:
        load(settings, path)

    assert caught.value.problems == (problem,)


JUNK: tuple[Any, ...] = (
    *(None, True, -1, 1.5, float("nan"), 10**30, 20260101),
    *("", "x", "9:00", "NaN", "1e-4", "가" * 300, "\ud800", "2026-12-23T01:00:00"),
    *([], {}, ["x"], {"x": 1}),
)


@pytest.mark.parametrize("name", ["krx_calendar.json", "fee_tax.json"])
def test_every_problem_is_written_for_the_operator(
    tmp_path: Path, settings: TraderSettings, name: str
) -> None:
    """어느 자리에 무엇을 잘못 적어도 한국어 이유가 나온다. 검증 라이브러리의 영어 문장도, 다른
    예외도 새지 않는다. 원장을 지워 두어, 내용에 문제가 없는 파일은 원장을 찾다가 멈춘다."""
    settings.ledger_path.unlink()
    document = seed(name)
    for key in document.keys() & {"years", "fees", "taxes"}:  # 자리마다 한 행이면 충분하다
        document[key] = document[key][:1]
    for year in document.get("years", ()):
        year.update(closed=year["closed"][:1], special=year["special"][:1])

    def places(node: Any) -> Iterator[tuple[Any, Any]]:
        for key in list(node) if isinstance(node, dict) else range(len(node)):
            yield node, key
            if isinstance(node[key], (dict, list)):
                yield from places(node[key])

    path = tmp_path / "in.json"
    reasons = set()
    for holder, key in list(places(document)):
        kept = holder[key]
        for junk in JUNK:
            holder[key] = junk
            path.write_text(json.dumps(document), encoding="utf-8")
            with pytest.raises((ConfigError, SchemaMismatchError)) as caught:
                load(settings, path)
            if isinstance(caught.value, ConfigError):
                assert caught.value.problems
                reasons.update(text.split(": ", 1)[1] for text in caught.value.problems)
        holder[key] = kept

    assert len(reasons) > 10
    assert [reason for reason in reasons if re.search("[a-z]+ [a-z]+ ", reason)] == []
    assert [reason for reason in reasons if "값이 규칙과 다르다" in reason] == []  # 이유를 모른다


def test_long_file_name_is_cut_in_the_source(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    name = f"{'k' * 240}.json"
    load(settings, write("krx_calendar.json", as_=name))

    sources = {row["source"] for row in reference_data(settings)["market_calendar_years"]}
    assert sources == {f"operator:{name}"[:200]}


def test_import_accepts_a_byte_order_mark(
    tmp_path: Path, settings: TraderSettings, write: Callable[..., Path]
) -> None:
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + write("fee_tax.json").read_bytes())

    assert load(settings, path).taxes == 18


def test_import_is_one_transaction(
    settings: TraderSettings, write: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """옛 날짜를 지운 뒤에 실패하면 그 해의 캘린더가 통째로 사라진다. 전부 되돌려야 한다."""
    before = reference_data(settings)
    monkeypatch.setattr(migrate_module, "_ADD_DAY", "INSERT INTO nowhere (id) VALUES (1)")

    with pytest.raises(LedgerUnavailableError):
        load(settings, write("krx_calendar.json"))

    assert reference_data(settings) == before


def test_import_needs_an_existing_ledger(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    settings.ledger_path.unlink()

    with pytest.raises(SchemaMismatchError, match="원장이 없다") as caught:
        load(settings, write("fee_tax.json"))

    assert caught.value.found is None
    assert not settings.ledger_path.exists()


def test_import_needs_the_current_schema_and_profile(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    path = write("fee_tax.json")
    alter(settings, "UPDATE kv SET value_json = '\"mock-live\"' WHERE key = 'profile'")
    with pytest.raises(ConfigError, match=r"mock-live.*sim-live"):
        load(settings, path)

    alter(settings, "UPDATE schema_migrations SET checksum = substr(checksum || '0', 2)")
    with pytest.raises(SchemaMismatchError):
        load(settings, path)


def test_refused_import_keeps_what_a_crash_left(
    settings: TraderSettings, write: Callable[..., Path]
) -> None:
    """trader가 강제로 죽어 `-wal`이 남은 원장. 거부하면 그대로 두고, 받아들이면 합친다."""
    ledger = settings.ledger_path
    wal = ledger.with_name(f"{ledger.name}-wal")

    def crash_after(sql: str) -> tuple[bytes, bytes]:
        with closing(sqlite3.connect(ledger, isolation_level=None)) as dying:
            dying.execute("PRAGMA wal_autocheckpoint = 0")
            dying.execute(sql)
            left = ledger.read_bytes(), wal.read_bytes()
        ledger.write_bytes(left[0])
        wal.write_bytes(left[1])
        return left

    path = write("fee_tax.json")
    left = crash_after("UPDATE kv SET value_json = '\"mock-live\"' WHERE key = 'profile'")
    with pytest.raises(ConfigError):
        load(settings, path)
    assert (ledger.read_bytes(), wal.read_bytes()) == left

    crash_after("UPDATE kv SET value_json = '\"sim-live\"' WHERE key = 'profile'")
    assert load(settings, path).taxes == 18
    assert not wal.exists()


def test_import_into_a_locked_ledger(settings: TraderSettings, write: Callable[..., Path]) -> None:
    with closing(sqlite3.connect(settings.ledger_path, isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(LedgerUnavailableError, match="SQLITE_BUSY"):
            load(settings, write("fee_tax.json"))


# --------------------------------------------------------------------------- 유니버스 후보


def test_universe_seed(settings: TraderSettings) -> None:
    symbols = read_universe_seed()

    assert len(symbols) == len(set(symbols)) == 57
    assert all(re.fullmatch(r"[0-9A-Z]{6}", symbol) for symbol in symbols)
    assert all(symbol.endswith("0") for symbol in symbols[:10])  # 시뮬레이터의 종목(보통주)
    assert set(settings.agent_regime_proxies) <= set(symbols)
    hints = [row["hint"] for row in seed("universe_seed.json")["candidates"]]
    assert not [hint for hint in hints if re.search(r"레버리지|인버스|2X", hint)]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda d: d["candidates"].append({"symbol": "005930"}), "candidates[57]"),
        (lambda d: d["candidates"][0].update(symbol="5930"), "candidates[0].symbol"),
        (lambda d: d["candidates"].clear(), "candidates: 비어 있다"),
        (lambda d: d.pop("candidates"), "candidates: 필수 항목이 없다"),
    ],
)
def test_broken_universe_seed_is_refused(package: Path, change: Change, reason: str) -> None:
    edit_seed(package, "universe_seed.json", change)

    with pytest.raises(ContractError, match=r"universe_seed\.json") as caught:
        read_universe_seed()

    assert reason in str(caught.value)

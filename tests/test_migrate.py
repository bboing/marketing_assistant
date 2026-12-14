from app import migrate


def test_migration_files_are_ordered_and_named(tmp_path):
    for n in ["002_b.sql", "001_a.sql", "notes.txt"]:
        (tmp_path / n).write_text("SELECT 1;")
    assert [n for n, _ in migrate.pending_files(str(tmp_path))] == ["001_a", "002_b"]


def test_missing_directory_means_nothing_to_apply(tmp_path):
    assert migrate.pending_files(str(tmp_path / "none")) == []


def test_shipped_migrations_are_numbered_without_gaps_or_duplicates():
    names = [n for n, _ in migrate.pending_files()]
    nums = [int(n.split("_")[0]) for n in names]
    assert nums == list(range(1, len(nums) + 1)), names
    assert migrate.BASELINE_NAME < names[0]                 # 기준 스키마가 항상 먼저

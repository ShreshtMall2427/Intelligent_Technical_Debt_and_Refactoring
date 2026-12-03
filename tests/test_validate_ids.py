from refactoring.validate import normalise_test_id
from refactoring.validate import tests_preserved as gate_ok


def _run(ids):
    return {"report_valid": True, "returncode": 0, "passed": len(ids), "errors": 0,
            "passed_ids": ids, "collected_ids": ids, "failed_ids": []}


def test_absolute_path_params_compare_equal_across_checkouts():
    old = "t::test_x[C:\\old dir\\repo\\tests\\test_utils.py]"
    new = "t::test_x[c:\\Users\\me\\moved\\tests\\test_utils.py]"
    assert normalise_test_id(old) == normalise_test_id(new) == "t::test_x[<abs>/test_utils.py]"
    assert gate_ok(_run([old, "t::ok"]), _run([new, "t::ok"]))


def test_ordinary_ids_untouched_and_missing_tests_still_rejected():
    ident = "t::test_url[InvalidSchema-localhost:3128]"
    assert normalise_test_id(ident) == ident
    assert not gate_ok(_run([ident, "t::ok"]), _run(["t::ok"]))

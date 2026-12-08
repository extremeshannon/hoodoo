from app.mfg.glb_inspect import inspect_glb
from tests.test_mfg_model_revisions import make_test_glb


def test_inspect_test_fixture_glb():
    data = make_test_glb(["Shell", "Cuff"], "inspect")
    report = inspect_glb(data)
    names = {item["name"] for item in report["materials"]}
    assert "Shell" in names
    assert "Cuff" in names
    assert len(report["meshes"]) == 2
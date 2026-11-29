from uuid import UUID

from backend.app.main import _filters


def test_asset_filter_can_scope_results_to_one_dataset():
    dataset_id = UUID("bb52c99e-deb2-4b64-9b90-eadd09a78c66")
    where, params = _filters(None, None, None, None, "-101.95,32.01,-101.94,32.02", dataset_id)
    assert "a.dataset_id = %s" in where
    assert "ST_Intersects(a.geom" in where
    assert params == [dataset_id, -101.95, 32.01, -101.94, 32.02]


def test_no_dataset_filter_leaves_workspace_scope_unchanged():
    where, params = _filters(None, None, None, None, None)
    assert where == ""
    assert params == []

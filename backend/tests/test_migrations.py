"""Data migrations run against real rows: the site authorisation columns become one JSON map."""
import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def _migrate(targets):
    ex = MigrationExecutor(connection)
    ex.migrate(targets)
    return MigrationExecutor(connection).loader.project_state(targets).apps


@pytest.mark.django_db(transaction=True)
def test_site_authorisations_copy_into_json(world, eng):
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    try:
        old = _migrate([("delivery", "0004_governance_item")])
        Site = old.get_model("delivery", "ProgrammeSite")
        assert "saps_status" in {f.name for f in Site._meta.fields}
        Site.objects.create(engagement_id=eng["id"], name="Hub A", saps_status="granted", saps_ref="S-1",
                            municipal_status="applied", municipal_ref="M-9", waste_status="not_started")
        new = _migrate([("delivery", "0005_site_authorisations_json")])
        x = new.get_model("delivery", "ProgrammeSite").objects.get(name="Hub A")
        assert x.authorisations == {"saps": {"status": "granted", "ref": "S-1"},
                                    "municipal": {"status": "applied", "ref": "M-9"},
                                    "waste": {"status": "not_started", "ref": ""}}
    finally:
        _migrate(latest)

from decimal import Decimal

import pytest

from apps.methodology.loader import load_methodology
from apps.methodology.models import (
    ClassificationBand,
    Dimension,
    Domain,
    Gate,
    Indicator,
    LegalRegisterEntry,
    MethodologyVersion,
    Segment,
    SizeThreshold,
)

pytestmark = pytest.mark.django_db

CRITICAL = {"D02-G", "D03-G", "D04-G", "D04-E", "D07-G", "D10-G", "D10-E"}  # spec section 7.1


@pytest.fixture
def v():
    return load_methodology()


def test_catalogue_shape(v):
    assert Domain.objects.filter(version=v).count() == 12
    assert Dimension.objects.filter(version=v).count() == 6
    assert Indicator.objects.filter(version=v).count() == 72
    assert ClassificationBand.objects.filter(version=v).count() == 6
    assert Gate.objects.filter(version=v).count() == 8
    assert Segment.objects.filter(version=v).count() == 9
    assert SizeThreshold.objects.filter(version=v).count() == 15
    assert LegalRegisterEntry.objects.filter(version=v).count() == 13
    assert v.status == "provisional"


def test_flags_match_spec(v):
    inds = Indicator.objects.filter(version=v)
    assert set(inds.filter(critical=True).values_list("code", flat=True)) == CRITICAL
    assert inds.filter(rapid_screen=True).count() == 24  # G and E of 12 domains
    assert inds.filter(fri_member=True).count() == 14


def test_weights(v):
    assert sum(Dimension.objects.filter(version=v).values_list("weight", flat=True)) == Decimal("100")
    d03g = Indicator.objects.get(version=v, code="D03-G")
    assert d03g.weight == Decimal("20")
    # spec 6.1 worked check: D03 weights 15/20/20/20/10/15 sum to 100
    assert sum(Indicator.objects.filter(version=v, domain__code="D03").values_list("weight", flat=True)) == Decimal("100")


def test_anchors_and_exemplars(v):
    for ind in Indicator.objects.filter(version=v):
        assert [a["score"] for a in ind.anchors] == [0, 1, 2, 3, 4, 5]
    d10g = Indicator.objects.get(version=v, code="D10-G")
    assert d10g.anchors[2]["description"].startswith("Registered or licensed")
    assert d10g.question and d10g.evidence_checklist
    assert Indicator.objects.get(version=v, code="D01-G").anchors[0]["description"] == "Confirmed no capability"


def test_register_unreviewed_and_size_thresholds(v):
    assert not LegalRegisterEntry.objects.filter(version=v).exclude(review_status="unreviewed").exists()
    t = SizeThreshold.objects.get(version=v, sector="Wholesale", size_class="small")
    assert (t.max_fte, t.max_turnover_zar) == (50, Decimal("80000000.00"))


def test_reload_rules(v):
    with pytest.raises(ValueError):
        load_methodology()
    load_methodology(replace=True)
    assert MethodologyVersion.objects.count() == 1
    assert Indicator.objects.count() == 72

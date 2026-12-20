import pytest

pytest.importorskip("matplotlib")
import matplotlib

matplotlib.use("Agg")


def test_plot_writes_a_figure(small_net, tmp_path):
    fig = small_net.plot(path=tmp_path / "net.png")
    assert (tmp_path / "net.png").stat().st_size > 1000
    labels = {t.get_text() for t in fig.axes[0].texts}
    assert {"KINA", "SUBB S10"} <= labels


def test_plot_options(small_net):
    small_net.plot(label=None, layout="circular")
    with pytest.raises(ValueError, match="layout"):
        small_net.plot(layout="spiral")
    with pytest.warns(UserWarning, match="unreadable"):
        small_net.plot(max_nodes=2)

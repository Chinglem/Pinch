"""Regression checks for direct per-side BrowDown remapping."""
from output_vrcft import Mapper, reference, samples


def test_neutral_brows_are_relaxed():
    model = Mapper(reference, samples)
    out, active = model.predict(samples['自然放松'])
    assert out['BrowLowererL'] == 0
    assert out['BrowLowererR'] == 0
    assert active['brow'][1] == 0


def test_brow_down_remaps_linearly_and_independently():
    rest = dict(samples['自然放松'], BrowDown_L=.07, BrowDown_R=.07)
    furrow = dict(rest, BrowDown_L=.17, BrowDown_R=.17)
    rows = {**samples, '自然放松': rest, '皱眉': furrow}
    model = Mapper(reference, rows)

    relaxed, _ = model.predict(rest)
    half, half_active = model.predict(dict(rest, BrowDown_L=.12, BrowDown_R=.12))
    full, full_active = model.predict(furrow)
    assert relaxed['BrowLowererL'] == relaxed['BrowLowererR'] == 0
    assert 0 < half_active['brow'][1] < full_active['brow'][1] == 1
    assert abs(half['BrowLowererL'] - reference['皱眉']['BrowLowererL'] * half_active['brow'][1]) < 1e-6
    assert abs(half['BrowLowererR'] - reference['皱眉']['BrowLowererR'] * half_active['brow'][1]) < 1e-6
    assert full['BrowLowererL'] == reference['皱眉']['BrowLowererL']
    assert full['BrowLowererR'] == reference['皱眉']['BrowLowererR']

    left_only, left_active = model.predict(dict(rest, BrowDown_L=.17))
    right_only, right_active = model.predict(dict(rest, BrowDown_R=.17))
    assert left_active['brow'][1] == right_active['brow'][1] == 1
    assert left_only['BrowLowererL'] == reference['皱眉']['BrowLowererL']
    assert right_only['BrowLowererR'] == reference['皱眉']['BrowLowererR']


def test_weak_saved_pose_does_not_block_live_furrow():
    # These are the current saved profile values and representative values
    # from the user's continuous capture. The saved pose itself is too weak
    # to be a useful scale, while live furrowing has a clear signal.
    rest = dict(samples['自然放松'], BrowDown_L=.0716, BrowDown_R=.0748)
    saved_furrow = dict(rest, BrowDown_L=.0670, BrowDown_R=.0769)
    rows = {**samples, '自然放松': rest, '皱眉': saved_furrow}
    model = Mapper(reference, rows)

    neutral, _ = model.predict(rest)
    drift, _ = model.predict(dict(rest, BrowDown_L=.0829, BrowDown_R=.0676))
    live_furrow, active = model.predict(dict(rest, BrowDown_L=.1150, BrowDown_R=.1682))
    assert neutral['BrowLowererL'] == neutral['BrowLowererR'] == 0
    assert drift['BrowLowererL'] == drift['BrowLowererR'] == 0
    assert active['brow'][1] > .5
    assert live_furrow['BrowLowererL'] > .25
    assert live_furrow['BrowLowererR'] > .23


if __name__ == '__main__':
    test_neutral_brows_are_relaxed()
    test_brow_down_remaps_linearly_and_independently()
    test_weak_saved_pose_does_not_block_live_furrow()
    print('Brow mapping OK')

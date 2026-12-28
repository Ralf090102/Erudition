def test_everywhere():
    pass


def test_on_macos():
    import sys
    assert sys.platform != 'darwin'

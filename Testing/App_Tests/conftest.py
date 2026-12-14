"""Shared test helpers: ONE Tk window for every GUI test of the run (creating more Tk windows in the same process
fails now and then on Windows)."""
import pytest


@pytest.fixture(scope="session")
def tk_root():
    import tkinter
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display")
    root.withdraw()
    yield root
    root.destroy()


def fresh(root):
    """The shared window, emptied of what the previous test built."""
    for child in root.winfo_children():
        child.destroy()
    return root

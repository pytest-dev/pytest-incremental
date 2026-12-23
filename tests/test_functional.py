import os
import sys

pytest_plugins = 'pytester', 'pytest_incremental'


def get_results(recorder):
    '''filter records to get only call results'''
    results = {}
    for result in recorder.getreports():
        when = getattr(result, 'when', None)
        if  when is None:
            continue
        test_name = result.nodeid.split('::')[-1]
        results[test_name, when] = result.outcome
    return results

def count_calls(results):
    """count number of "call" nodeid's in results"""
    return len(list(r for r in results.keys() if r[1]=='call'))



TEST_SAMPLE = """
def test_foo():
    assert True
def test_bar():
    assert True
"""


def test_list_deps(testdir, capsys):
    test = testdir.makepyfile(TEST_SAMPLE)
    args = ['--inc-deps', test]
    testdir.inline_run(*args)
    out = capsys.readouterr()[0].splitlines()
    assert ' - test_list_deps.py: test_list_deps.py' in out


def test_list_outdated(testdir, capsys):
    test = testdir.makepyfile(TEST_SAMPLE)
    args = ['--inc-outdated', test]
    testdir.inline_run(*args)
    out = list(reversed(capsys.readouterr()[0].splitlines()))
    while(out):
        line = out.pop()
        if line == 'List of outdated test files:':
            outdated_list = out.pop()
            assert 'test_list_outdated.py' in outdated_list
            break
    else:  # pragma: no cover
        assert False, 'outdated list not found'


def test_list_outdated_none(testdir, capsys):
    test = testdir.makepyfile(TEST_SAMPLE)
    testdir.inline_run('--inc', test)  # run so tests are not outdated
    testdir.inline_run('--inc-outdated', test)
    out = capsys.readouterr()[0].splitlines()
    assert 'All test files are up to date' in out


def test_graph(testdir, capsys):
    test = testdir.makepyfile(TEST_SAMPLE)
    args = ['-v', '--inc-graph', test]
    testdir.inline_run(*args)
    out = capsys.readouterr()[0].splitlines()
    assert 'Graph dot file written in deps.dot' in out


def test_fail_always_reexecute_test(testdir):
    TEST_FAIL = """
def foo():
    return 'foo'
def test_foo():
    assert 'bar' == foo()
"""

    test = testdir.makepyfile(TEST_FAIL)
    args = ['--inc', test]

    # first time failed
    rec = testdir.inline_run(*args)
    results = get_results(rec)
    assert results['test_foo', 'call'] == 'failed'

    # second time re-executed
    rec2 = testdir.inline_run(*args)
    results2 = get_results(rec2)
    assert results2['test_foo', 'call'] == 'failed'



def test_ok_reexecute_only_if_changed(testdir, capsys):
    TEST_OK =  """
def foo():
    return 'foo'
def test_foo():
    assert 'foo' == foo()
"""

    TEST_OK_2 =  """
def foo():
    return 'foo'
def test_foo():
    assert 'foo' == foo()
def test_bar():
    assert True
"""
    # first time
    test = testdir.makepyfile(TEST_OK)
    args = ['--inc', str(test)]

    # first time passed
    rec = testdir.inline_run(*args)
    results = get_results(rec)
    assert results['test_foo', 'call'] == 'passed'
    assert count_calls(results) == 1

    # second time not executed because up-to-date
    rec2 = testdir.inline_run(*args)
    results2 = get_results(rec2)
    assert count_calls(results2) == 0
    out = capsys.readouterr()[0].splitlines()
    assert '== 1 deselected' in out[-1]

    # TODO remove when py.test 2.8 is released
    if 'test_ok_reexecute_only_if_changed' in sys.modules: # pragma: no cover
        del sys.modules['test_ok_reexecute_only_if_changed']

    # change module
    test.write(TEST_OK_2)
    # re-execute tests
    rec3 = testdir.inline_run(*args)
    results3 = get_results(rec3)
    print(rec3.getreports(), results3)
    assert results3['test_foo', 'call'] == 'passed'
    assert results3['test_bar', 'call'] == 'passed'
    assert count_calls(results3) == 2




def test_skip_same_behaviour_as_passed(testdir):
    TEST_SKIP =  """
import pytest

@pytest.mark.skipif("True")
def test_my_skip():
    assert False # not executed

@pytest.mark.xfail
def test_my_fail():
    assert False
"""
    # first time
    test = testdir.makepyfile(TEST_SKIP)
    args = ['--inc', test]

    rec = testdir.inline_run(*args)
    results = get_results(rec)
    assert results['test_my_skip', 'setup'] == 'skipped'
    assert results['test_my_fail', 'call'] == 'skipped'

    # second time not executed because up-to-date
    rec2 = testdir.inline_run(*args)
    results2 = get_results(rec2)
    assert count_calls(results2) == 0


def test_keyword_dont_save_success(testdir, capsys):
    test = testdir.makepyfile(TEST_SAMPLE)
    testdir.inline_run('--inc', '-k', 'foo', test)
    out = capsys.readouterr()[0].splitlines()
    assert 'WARNING: incremental not saving results because -k was used' in out

    rec = testdir.inline_run('--inc', test)
    results = get_results(rec)
    assert results['test_foo', 'call'] == 'passed'
    assert results['test_bar', 'call'] == 'passed'


def test_xdist_not_supported(testdir, capsys):
    from _pytest.main import ExitCode
    test = testdir.makepyfile(TEST_SAMPLE)
    got = testdir.inline_run('--inc', '-n', '2', test)
    assert got.ret == ExitCode.USAGE_ERROR
    err = capsys.readouterr()[1].splitlines()
    msg = 'ERROR: Plugin incremental is not compatible with plugin xdist.'
    assert msg in err


def test_inc_path(testdir, capsys):
    sub = testdir.mkdir('sub')
    base = os.path.relpath(str(sub)) # pass a relative path
    with open('sub/test_x.py', 'w') as fp:
        fp.write(TEST_SAMPLE)
    args = ['-v', '--inc', '--inc-path', base, base]
    testdir.inline_run(*args)
    out = capsys.readouterr()[0].splitlines()
    assert any(
        line.startswith('sub/test_x.py::test_foo PASSED')
        for line in out
    )


def test_norecursedirs(testdir, capsys):
    testdir.makefile(
        '.ini',
        pytest='[pytest]\nnorecursedirs = ignored **/snapshots\n',
    )
    testdir.makepyfile(test_ok=TEST_SAMPLE)
    ignored = testdir.mkdir('ignored')
    ignored.join('mod_ignored.py').write('x = 1\n')
    snaps = testdir.mkdir('sub').mkdir('snapshots')
    snaps.join('mod_snap.py').write('y = 2\n')

    testdir.inline_run('--inc-deps')
    out = capsys.readouterr()[0].splitlines()
    assert ' - test_ok.py: test_ok.py' in out
    assert not any('mod_ignored.py' in line for line in out)
    assert not any('mod_snap.py' in line for line in out)

    rec = testdir.inline_run('--inc')
    results = get_results(rec)
    assert results['test_foo', 'call'] == 'passed'
    assert results['test_bar', 'call'] == 'passed'


def test_ignore_options(testdir, capsys):
    testdir.makepyfile(test_ok=TEST_SAMPLE)
    ignored_dir = testdir.mkdir('ignored_dir')
    ignored_dir.join('mod_dir.py').write('x = 1\n')
    testdir.tmpdir.join('ignored_file.py').write('y = 2\n')
    glob_dir = testdir.mkdir('glob_dir')
    glob_dir.join('mod_glob.py').write('z = 3\n')

    testdir.inline_run(
        '--inc-deps',
        '--ignore=ignored_dir',
        '--ignore=ignored_file.py',
        '--ignore-glob=*glob_dir*',
    )
    out = capsys.readouterr()[0].splitlines()
    assert ' - test_ok.py: test_ok.py' in out
    assert not any('mod_dir.py' in line for line in out)
    assert not any('ignored_file.py' in line for line in out)
    assert not any('mod_glob.py' in line for line in out)


def test_ignore_virtualenv(testdir, capsys):
    testdir.makepyfile(test_ok=TEST_SAMPLE)
    venv_dir = testdir.mkdir('custom_env')
    venv_dir.join('pyvenv.cfg').write('home = /usr/bin\n')
    venv_dir.join('site_mod.py').write('x = 1\n')

    testdir.inline_run('--inc-deps')
    out = capsys.readouterr()[0].splitlines()
    assert ' - test_ok.py: test_ok.py' in out
    assert not any('site_mod.py' in line for line in out)

    testdir.inline_run('--inc-deps', '--collect-in-virtualenv')
    out_venv = capsys.readouterr()[0].splitlines()
    assert any('site_mod.py' in line for line in out_venv)


def test_explicit_ignored_test_file(testdir):
    testdir.makefile('.ini', pytest='[pytest]\nnorecursedirs = ignored\n')
    ignored = testdir.mkdir('ignored')
    test_file = ignored.join('test_explicit.py')
    test_file.write(TEST_SAMPLE)

    rec = testdir.inline_run('--inc', str(test_file))
    results = get_results(rec)
    assert results['test_foo', 'call'] == 'passed'
    assert results['test_bar', 'call'] == 'passed'

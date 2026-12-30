"""The text a person pastes into a bug tracker: what the network was like, what was marked, how to have it again.

Plain lines with a hyphen, because Jira, GitHub and a mail all take those. In the language of the window, and
without the name and the addresses of this computer: "Copy all" in the details has them.
"""
from ... import appinfo
from ...gui import session_repro
from ...i18n import T
from ...repro import session_command
from . import counters, questions
from .times import face, lasted


def there_is(program):
    """Has there been a session to tell of?"""
    return program.story.told


def for_bug(program):
    """A session that was never changed: its network, then its bugs. One that was: everything by its time, so that
    above every bug stands the network it was seen in."""
    story = program.story
    if not story.told:
        return ""
    bugs = story.bugs()
    lines = [f"{appinfo.APP_NAME} {appinfo.__version__}", "", *(f"- {name}: {said}" for name, said in _facts(program))]
    if story.changes:
        lines += ["", T("win.report.course"), *_course(story, bugs)]
    elif bugs:
        lines += ["", f"{T('win.story.bugs')}:", *(_line(event[0], story.bug(event)) for event in bugs)]
    settings = session_repro.settings_of(program.app)
    if settings is not None:
        lines += ["", T("win.report.repeat"), session_command(program.session.engine, settings)]
    return "\n".join(lines)


def _line(at, said):
    return f"- {face(at)}  {said}"


def _facts(program):
    """The network, unless it was changed on the way, then the session and what became of its packets."""
    story, info, stats = program.story, program.session.engine.session_info(), program.samples.stats
    facts = story.simulated()
    if story.changes:       # the values stand in the course of the session, each with its time
        kept = {"changes", "whose"} if _one_target(story) else {"changes"}
        facts = [fact for fact in facts if fact[0] in kept]
    yield from ((name, said) for _key, name, said, _tip in facts)
    yield T("session.start"), info["start"] or "-"
    yield T("session.duration"), lasted(info["elapsed"])
    lost, why = f"{counters.lost_percent(stats):.1f}%", counters.why_lost(stats)
    yield T("win.live.lost"), f"{lost} ({why})" if why else lost


def _one_target(story):
    """Did the whole session touch the same traffic? Then it is said once."""
    return len({questions.whose(stage.settings) for stage in story.stages}) == 1


def _course(story, bugs):
    """What ran from when, and under it the bugs that were seen in it."""
    once = _one_target(story)
    for stage in story.stages:
        said = story.in_line(stage)
        yield _line(stage.at, said if once else f"{said} · {questions.whose(stage.settings)}")
        yield from (_line(event[0], story.bug(event)) for event in bugs if story.about(event).stage is stage)


def copy(program):
    """Onto the clipboard, with a word about it at the pointer."""
    program.copy(for_bug(program), T("win.report.copy"))

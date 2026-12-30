"""The new window under the names of the old one's ``App``.

Four parts serve both windows until the old one goes: the CSV files, the report, the AI assistants' way
into the window and the shortcuts that work from other programs. They ask an ``app`` for things, and this
gives them. Nothing else in ``window/`` may use it. It goes away together with the old window.
"""
import functools

from ...i18n import T, current_language
from ...settings import DEFAULT_SETTINGS


class _Root:
    """``root.after``, and a place for what those parts keep per window."""

    def __init__(self, program):
        self._program = program

    def after(self, ms, call, *args):
        self._program.desk.later(ms, functools.partial(call, *args))


class _Var:
    """A field of the form. What is set waits for ``on_form_changed``, so forty of them are one change."""

    def __init__(self, app, key):
        self._app, self._key = app, key

    def get(self):
        return self._app.asked.get(self._key, self._app.program.form.values[self._key])

    def set(self, value):
        self._app.asked[self._key] = value


class _Loop:
    def __init__(self, program):
        self._scenario = program.scenario

    def get(self):
        return self._scenario.loop

    def set(self, on):
        if bool(on) != self._scenario.loop:
            self._scenario.loop = on


class _Form:
    """What the shared parts of the old window ask of its form. This window's form checks and draws itself."""

    def validate_all(self):
        """Every value was checked when it was typed."""

    def apply_overrides(self):
        """There is nothing to lay over the values: ``core/form.py`` holds them all."""

    def set_values(self, _values):
        """The pages listen to the form, so nobody has to fill them in."""


class SharedApp:
    assistant_warning = None            # the banner is one of ``core/warnings.py``

    def __init__(self, program):
        self.program, self.root, self.form = program, _Root(program), _Form()
        self.engine, self.ui, self.session = program.session.engine, program.ui, _Session(program)
        self.asked = {}
        self.vars = {key: _Var(self, key) for key in DEFAULT_SETTINGS}
        self.toggles = {}
        self.loop_var = _Loop(program)
        self.log, self.pref, self.set_pref = program.log.say, program.prefs.__getitem__, program.prefs.put
        self.profiles = program.networks.store
        self.windows = self

    # -- the form ---------------------------------------------------------------------------------- #
    def on_form_changed(self):
        asked, self.asked = self.asked, {}
        self.program.form.replace(asked)

    def _settings_to_widgets(self, settings):
        self.program.form.replace({**DEFAULT_SETTINGS, **settings})

    def _settings_from_widgets(self):
        return self.program.form.settings()

    def _raw_settings(self):
        return self.program.form.raw()

    _settings_for_form = _raw_settings

    def _filter_cli_key(self):
        return self.program.form.values["filter"]

    def set_filter_cli_key(self, key):
        self.asked["filter"] = key

    def _is_dirty(self):
        form = self.program.form
        return bool(form.faults or form.pending() or form.waiting())

    @property
    def _profile_key(self):
        return self.program.form.profile

    # -- the scenario ------------------------------------------------------------------------------ #
    @property
    def _scenario(self):
        return self.program.scenario.chosen

    @_scenario.setter
    def _scenario(self, scenario):
        self.program.scenario.chosen = scenario

    @property
    def _scenario_name(self):
        return self.program.scenario.name

    @_scenario_name.setter
    def _scenario_name(self, name):
        self.program.scenario.name = name

    def _update_scenario_label(self):
        self.program.scenario.changed.emit()

    # -- the session --------------------------------------------------------------------------------- #
    @property
    def running(self):
        return self.program.session.running

    def apply_if_running(self):
        self.program.session.apply()

    @property
    def _is_admin(self):
        return self.program.may_capture

    @property
    def _lang(self):
        return current_language()

    # -- what is on the screen ------------------------------------------------------------------------- #
    @property
    def _page_id(self):
        return self.program.page

    def open_ids(self):
        return []

    @property
    def last_snapshot(self):
        return self.program.samples.stats

    @property
    def _log_lines(self):
        return self.program.log.tail(1000)

    def scoped_view(self):
        return self.program.samples.targeted

    @property
    def conn_query(self):
        return self.program.connections.query

    @property
    def conn_sort(self):
        return {"col": self.program.connections.sort, "reverse": self.program.connections.descending}

    @property
    def proc_map(self):
        return self.program.connections.names

    def copy_to_clipboard(self, text):
        self.program.to_clipboard(text)

    def exported(self, fault):
        """From the thread that wrote a CSV file. "" = it is there."""
        def say():
            if fault:
                self.program.desk.fault(T("log.csv_error"), f"{T('win.export.failed')}\n\n{fault}")
            else:
                self.program.desk.tell(T("win.export.saved"))
                self.program.support.did(by_hand=True)
        self.program.hand_over(say)

    def flash(self):
        self.program.desk.flash()

    def ask_save_path(self, title, folder, name, ext):
        return self.program.desk.save_path(title, folder, name, ext)

    def fire_global(self, action):
        self.program.fire(action)


class _Session:
    """``app.session`` of the old window."""

    def __init__(self, program):
        self._program = program

    @property
    def _real(self):
        return self._program.session

    @property
    def transition(self):
        return self._real.busy

    @property
    def closing(self):
        return self._real.closing

    @property
    def starting_with(self):
        return self._real.given

    def start(self):
        self._real.start()

    def stop(self):
        self._real.stop()

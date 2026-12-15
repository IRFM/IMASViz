# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The analysis gestures of one IMASViz session: events, spectra, physics cuts and campaigns.

Detect events on one curve, report the spectrum and cross-correlate two, the physics cuts of a campaign, and the HTML reports of each. Everything is read off the same curves the figures draw.

Every computation gesture keeps its result under a deterministic key in the
intermediate-data store (`data_cache`, reached through the `core_cache`
helpers): the reads it runs on are the expensive half, and the second ask of
the same computation -- same signals, same parameters, same case -- is a read
and not a recomputation. The cache never costs the computation: a store that
cannot be opened is one named log line, and the gesture runs as it did before
the store existed.
"""

from imasviz.VizAgent.core import EVENT_MARKER_CAP
from imasviz.VizAgent import report_document as report

# The pens the phase markers carry, one per signal: a marker only says
# which signal made it if it wears its colour, so the current's plateaus
# are one colour and the auxiliary's another. Teal is first, so a figure
# cut on one signal wears the pen it did before the colours came in, and
# the pens stay literal like the event mark's does -- the offscreen core
# keeps no GUI palette.
_PHASE_MARKER_PENS = ((42, 112, 122), (255, 122, 40), (176, 96, 208),
                      (96, 184, 128), (224, 184, 56), (224, 96, 144))


def _phasePen(index):
    """The RGB a signal's markers carry, by its place in the cut's signals:
    stable, so one signal wears one colour in the figure and in the report,
    whichever of the cut's signals it is."""
    return _PHASE_MARKER_PENS[index % len(_PHASE_MARKER_PENS)]


class AnalysisOps:
    """The physics: events, spectra, cuts and campaigns, with their reports."""

    # ------------------------------------------------------------------ marks
    #
    # Both mark families lay the same object -- a vertical at an instant -- and
    # both used to ask for one `pgPlotWidget` on the frame, which a window of
    # panels does not have: a Table Plot View and a Stacked Plot View keep no
    # figure of their own, each of their panels owning one. So the question is
    # asked here once, and the two families answer it the same way.

    def _markHosts(self, frame, figure_key, mark):
        """The plots a vertical mark can sit on, for the window named.

        `mark` names the mark in the refusal ('a mark', 'a boundary'), because
        the caller reads the refusal and not this docstring. A window of curves
        answers its one figure. A window of panels answers its panels -- but
        only the ones running along a clock: a mark is a position on the axis a
        curve was drawn along, and both families place it at an instant in
        seconds, so a line at 32 s under an axis of psi is a number on the
        wrong axis, not a marking. `QVizCurveAbscissa.TIME` is the identity the
        panel settled on when it drew, and `identityOf` answers it for a leaf
        coordinate that *is* a time base (`flux_loop[i].flux.time`), so both
        roads to a clock panel are taken.

        A panel window whose every panel runs along something else is refused
        with the abscissae it does answer, rather than sent off to "name the
        figure a curve was drawn in" -- the caller asked about this window, and
        what they can act on is which quantity of it is drawn along time.
        """
        plot = getattr(frame, 'pgPlotWidget', None)
        if plot is not None and hasattr(plot, 'addItem'):
            return [plot]
        asked = getattr(frame, 'panels', None)
        if callable(asked):
            from imasviz.VizDataAccess.QVizCurveAbscissa import TIME
            panels = list(asked())
            hosts = [panel.pgPlotWidget for panel in panels
                     if getattr(panel, 'pgPlotWidget', None) is not None
                     and getattr(panel, 'abscissa', (None, None))[0] == TIME]
            if hosts:
                return hosts
            raise ValueError(
                'The window "%s" holds %d panel(s), none of them drawn along '
                'a clock: %s is an instant, so it sits on the axis a curve '
                'runs along time. The panels of this window run along %s -- '
                'draw the quantity along time and the %s goes on its panel, '
                'or name the figure a curve was drawn along that instant in.'
                % (figure_key, len(panels), mark,
                   ', '.join([panel.abscissa[1] or 'nothing'
                              for panel in panels]) or 'nothing', mark))
        raise ValueError(
            'The window "%s" is not a curve figure: %s sits on the axis a '
            'curve was drawn along, so name the figure a curve was drawn in.'
            % (figure_key, mark))

    def _layMark(self, frame, plot, instant, pen):
        """One vertical on one plot, and the plot it went on recorded.

        The record is what takes the mark back off: a panel window has several
        plots, and the line itself does not say which one it was added to --
        measured on pyqtgraph 0.13.7, `InfiniteLine.parentItem()` answers the
        library's `ChildGroup`, not the `PlotItem` that holds it, so asking the
        line for its parent would remove nothing and answer that it did.
        """
        import pyqtgraph as pg

        line = pg.InfiniteLine(pos=float(instant), angle=90, pen=pen,
                               movable=False)
        plot.addItem(line)
        hosts = getattr(frame, '_eventMarkPlots', None)
        if hosts is None:
            hosts = {}
            frame._eventMarkPlots = hosts
        hosts[line] = plot
        return line

    def _takeMarksOff(self, frame, lines):
        """Take those marks off the plot each of them was laid on.

        A mark laid before this record existed -- the *Événements* entry of a
        curve figure keeps its own set on the same frame -- goes back through
        the frame's single figure, which is the only plot it can have come
        from. Refusing to remove a line is not a reason to stop taking the
        others off, so a line whose plot already went away is passed over.
        """
        hosts = getattr(frame, '_eventMarkPlots', None) or {}
        fallback = getattr(frame, 'pgPlotWidget', None)
        for line in lines:
            plot = hosts.pop(line, None) or fallback
            if plot is None:
                continue
            try:
                plot.removeItem(line)
            except Exception:
                pass

    def _readSignalForEvents(self, uri, path, along, indices):
        """The two axes an event is read on: what get_signal answers for the
        leaf, one array at a time. A leaf the read answers as more than one
        array is refused by name, because one event kind is read on one axis
        -- the value a figure of the same leaf draws, so detection and the
        plot are the same read."""
        payload = self.get_signal(
            uri, path, along=along,
            indices=None if indices is None else indices)
        if not isinstance(payload, dict) or payload.get('kind') != 'curve':
            kind = payload.get('kind') if isinstance(payload, dict) \
                else type(payload).__name__
            raise ValueError(
                'The leaf "%s" answers %r: an event is read on the one '
                'axis the read gives (name it with `along` and `indices`), '
                'not on a multi-array answer.' % (path, kind))
        x = payload.get('x')
        y = payload.get('y')
        if x is None or y is None:
            raise ValueError(
                'The read of "%s" answered but has no x and y an event can '
                'be read off: name the axis it runs on, or the element it '
                'is fixed on.' % path)
        return x, y

    def _readCurveSignal(self, uri, path, along, indices):
        """The two axes the leaf answers as a curve, one array at a time.

        The generic read the event detection, the spectrum and the
        cross-correlation all run on -- the value a figure of the same leaf
        draws, so the analysis and the plot are one read. `_readSignalForEvents`
        is that same read, kept under the earlier name."""
        return self._readSignalForEvents(uri, path, along, indices)

    def _addEventMarkers(self, frame, figure_key, block):
        """The event marks: one vertical per event, on every plot that holds
        the curve the events were read along, capped.

        A mark is a pyqtgraph InfiniteLine on the abscissa the curve runs
        along; the frame holds the set so clear_event_marks takes them off.
        More than the cap is refused by name, because dozens of lines are a
        wall across the curve, and the report is the shape that many events
        want. The cap counts the events, not the lines: a window of panels
        answers the same instants on each of its clock panels, which is the
        point of the window -- reading one quantity against the others -- and
        not a wall on any one of them.
        """
        import pyqtgraph as pg

        events = block['events']
        if len(events) > EVENT_MARKER_CAP:
            raise ValueError(
                'The signal holds %d %s event(s): a figure carries at most '
                '%d marks, and past that the lines are a wall -- the report '
                'is the shape that many want.'
                % (len(events), block['kind'], EVENT_MARKER_CAP))
        hosts = self._markHosts(frame, figure_key, 'a mark')
        pen = pg.mkPen((255, 122, 40), width=2)
        markers = []
        for plot in hosts:
            for event in events:
                markers.append(self._layMark(frame, plot, event['t'], pen))
        frame._eventMarkers = markers
        return len(markers)

    def detect_events(self, uri, path, kind, threshold=None,
                      prominence=None, min_distance=None, direction=None,
                      hysteresis=None, along=None, indices=None,
                      figure_key=None):
        """The events of one kind, read off the leaf's signal.

        `kind` `'elm'` (an excursion up), `'sawtooth'` (a crash down), or
        `'lh'` (a threshold crossing). The signal is the one `get_signal`
        answers for the leaf -- the value a figure of the same leaf draws --
        so what is detected and what is plotted are the same read. `threshold`
        / `prominence` / `min_distance` gate an ELM or a sawtooth;
        `threshold` / `direction` / `hysteresis` gate an L-H crossing, and a
        kind the caller did not pick refuses a parameter it does not take,
        by name. `along` and `indices` address the leaf the way `plot_one`
        and `get_signal` do, so the read is theirs.

        When `figure_key` names a figure of curves, the events are marked on
        it (capped; clear_event_marks takes the marks off). A window of panels
        -- a Table Plot View, a Stacked Plot View -- is marked on every panel
        drawn along a clock, since an event is an instant and a panel running
        along psi has no such axis; a window whose panels all run along
        something else is refused, naming those abscissae. A leaf the read
        answers as more than one axis is refused by name.
        """
        from imasviz.VizAnalysis.detect import detect

        # the parameters that gate the read ride in the key, so two asks
        # that differ in one gate are two entries and neither answers the
        # other's events; the read itself is the expensive half, and it is
        # what the cache keeps off the second ask
        gate = {}
        for pname, given in (('threshold', threshold),
                             ('prominence', prominence),
                             ('min_distance', min_distance),
                             ('direction', direction),
                             ('hysteresis', hysteresis)):
            if given is not None:
                gate[pname] = given
        params = dict(gate)
        params['along'] = along
        params['indices'] = indices
        operation = 'events_%s' % kind
        key = self._cacheKeyFor(operation, [path], uri=uri, params=params)
        block = self._cacheGet(key)
        if block is not None:
            self._logFor([uri], 'detect_events: %d %s event(s) served from '
                         'the cache (%s) for %s.'
                         % (block['count'], block['kind'], key, path))
        else:
            x, y = self._readSignalForEvents(uri, path, along, indices)
            block = detect(kind, x, y, **gate)
            self._cachePut(key, block, operation=operation,
                           signals=[path], uri=uri, params=params,
                           summary='%d %s event(s)'
                           % (block['count'], block['kind']))
            self._logFor([uri],
                         'detect_events: %d %s event(s) read off %s (the '
                         'mean spacing is %s s).'
                         % (block['count'], block['kind'], path,
                            block['period']['period_mean']))
        answer = dict(block)
        # the answer carries the key the events are kept under, so a later
        # ask -- plot(mode="values") above all -- can name it directly.
        answer['cache_key'] = key
        if figure_key is not None:
            # the marks are replayed on a hit: the window is part of what
            # the ask answered, and the block it is marked with is the same
            # one the first ask laid
            _record, frame = self._windowForKey(figure_key)
            answer['figure'] = figure_key
            answer['markers'] = self._addEventMarkers(frame, figure_key,
                                                       block)
        return answer

    def clear_event_marks(self, figure_key, signal=None):
        """The marks off a window: the event marks detect_events put there, or
        the phase markers find_plasma_phases did.

        Without `signal` every mark on the figure goes. With it, only the
        markers of the phase markers' signal the cut marked -- the current's,
        and not the auxiliary's, when that is what was asked -- and the rest
        stay. A signal the figure never marked is refused by name, and
        leaving the signal out is the take-every mark off. Safe to call when
        the figure holds no such marks: it answers the number it took off,
        zero in that case. A figure that is not in the session is refused the
        way the rest of the window gestures refuse.

        A mark goes back off the plot it was laid on, which for a window of
        panels is that panel's own figure -- one mark per panel, so the count
        it answers is the marks across the window, not the instants behind
        them.
        """
        record, frame = self._windowForKey(figure_key)
        if signal is not None:
            by_signal = getattr(frame, '_phaseMarkersBySignal', None)
            if not isinstance(by_signal, dict) or str(signal) not in by_signal:
                known = ', '.join(by_signal) if isinstance(by_signal, dict) \
                    else 'none'
                raise ValueError(
                    'The figure holds no phase markers for the signal "%s": '
                    'the signals it marked are %s -- name one of them, or '
                    'leave the signal out to take every mark off.'
                    % (signal, known))
            markers = list(by_signal[str(signal)]['lines'])
            self._takeMarksOff(frame, markers)
            del by_signal[str(signal)]
            frame._eventMarkers = [
                line for line in getattr(frame, '_eventMarkers', None) or []
                if line not in markers]
        else:
            markers = list(getattr(frame, '_eventMarkers', None) or [])
            self._takeMarksOff(frame, markers)
            frame._eventMarkers = []
            by_signal = getattr(frame, '_phaseMarkersBySignal', None)
            if isinstance(by_signal, dict):
                by_signal.clear()
        self._logFor(record.cases,
                     'clear_event_marks: %d mark(s) off %s%s.'
                     % (len(markers), figure_key,
                        ' (the "%s" signal)' % signal
                        if signal is not None else ''))
        return {'figure': figure_key, 'cleared': len(markers)}

    # ------------------------------------------------------------------ phases
    #
    # find_plasma_phases is the gesture that cuts a shot into its physical
    # phases. It reads the signals the caller names -- the same read get_signal
    # does, so a phase cut and the figure of a signal are one answer -- and asks
    # the pure layer `VizAnalysis.phases` for the plateaus and the cut. The
    # plateaus are the steady states a signal holds (the flat-top of the current,
    # the on of an auxiliary source); the cut is the shot along their edges, each
    # interval labelled for the phase(s) it holds.

    def _readPhaseSignal(self, uri, path, along, indices):
        """The two axes a phase is read off: what get_signal answers for the
        leaf, one curve at a time. A leaf the read answers as anything but one
        curve is refused by name, the way an event is -- a phase is cut on the
        value a figure of the same leaf draws."""
        payload = self.get_signal(
            uri, path, along=along,
            indices=None if indices is None else indices)
        if not isinstance(payload, dict) or payload.get('kind') != 'curve':
            kind = payload.get('kind') if isinstance(payload, dict) \
                else type(payload).__name__
            raise ValueError(
                'The leaf "%s" answers %r: a phase is read off the one curve '
                'the read gives (name it with `along` and `indices`), not a '
                'multi-array answer.' % (path, kind))
        x = payload.get('x')
        y = payload.get('y')
        if x is None or y is None or not y:
            raise ValueError(
                'The read of "%s" answers no curve a phase can be cut on: '
                'name the axis it runs on, or the element it is fixed on.'
                % path)
        return list(x), list(y)

    def _addPhaseMarkers(self, frame, figure_key, signals, signal=None):
        """The plateau boundaries on the window named, each worn by the signal
        it came from.

        `signals` is the cut's per-signal plateaus -- the list the pure layer
        answers, `[{name, role, plateaus}]` -- so a boundary is drawn in its
        signal's colour: the current's plateaus one pen, the auxiliary's
        another, and a mark and the text agree, because the text groups the
        plateaus by the same signal. A boundary is the start or the end of a
        plateau, read from the plateaus and not the merged segments, because
        the merge swallows the head sliver into the first plateau and would
        drop its start (the shot's first steady state is the one a physicist
        most wants marked). `signal` limits the marks to the one of `signals`
        it names, so the current's curve carries the current's plateaus and
        not the auxiliary's; a path it is not is refused by name. A pyqtgraph
        InfiniteLine on the abscissa the curve runs along, the way an event
        mark sits -- so on a window of panels it goes on every panel drawn
        along a clock, in the colour of the signal it came from: the page of
        quantities is read against the same cut, and a panel running along psi
        is left without one. The marks are held on the frame -- the flat set,
        and by signal -- so clear_event_marks can take them off, one signal or
        all, and the count is capped the way events are, a wall of lines being
        the report's shape."""
        import pyqtgraph as pg

        hosts = self._markHosts(frame, figure_key, 'a boundary')
        if not isinstance(signals, (list, tuple)) or not signals:
            raise ValueError(
                'The cut holds no signal to mark: the cut is built on the '
                'signals it answers, and none of them was given.')
        if signal is not None:
            names = [s['name'] for s in signals]
            if str(signal) not in names:
                raise ValueError(
                    'The signal "%s" is not one the cut is built on: its '
                    'signals are %s -- name one of them, and only its '
                    'plateaus are marked.' % (signal, ', '.join(names)))

        # plan each signal to mark: its edges (the plateau starts and ends)
        # and the pen it wears, stable by its place in the cut -- so a signal
        # is one colour in the figure and in the report, filtered or not
        plan = []
        for index, sig in enumerate(signals):
            name = sig['name']
            if signal is not None and name != str(signal):
                continue
            edges = sorted({round(float(p['t0']), 9)
                            for p in sig['plateaus']} |
                           {round(float(p['t1']), 9)
                            for p in sig['plateaus']})
            if not edges:
                continue
            plan.append((name, sig.get('role'),
                         _phasePen(index), edges))
        total = sum(len(edges) for _, _, _, edges in plan)
        if total > EVENT_MARKER_CAP:
            raise ValueError(
                'The cut holds %d plateau boundary(ies) on %d signal(s): a '
                'figure carries at most %d marks, and past that the lines '
                'are a wall -- the report is the shape that many want.'
                % (total, len(plan), EVENT_MARKER_CAP))
        if not plan:
            return 0
        by_signal = {}
        drawn = []
        for name, role, rgb, edges in plan:
            pen = pg.mkPen(rgb, width=2)
            lines = []
            for plot in hosts:
                for t in edges:
                    lines.append(self._layMark(frame, plot, t, pen))
            drawn.extend(lines)
            by_signal[name] = {'role': role, 'pen': rgb, 'lines': lines}
        frame._eventMarkers = drawn
        frame._phaseMarkersBySignal = by_signal
        return len(drawn)

    def find_plasma_phases(self, uri, signals, disruption_time=None,
                           power_on=None, flat_top_fraction=0.8,
                           disruption_floor=0.2, step_fraction=0.25,
                           error_plateau=0.05, min_plateau=None,
                           dist_plateau=None, along=None, indices=None,
                           signal=None, figure_key=None, name=None,
                           comment=None, progress=None):
        """Cut a shot into its physical phases, from the plateaus of its signals.

        `signals` is the explicit list of IMAS leaves the shot is cut on -- the
        current (`summary.global_quantities.ip`), the auxiliary sources
        (`lh_antennas.…power_forward`, `ic_antennas.…power_forward`), `W_MHD`
        (`equilibrium.time_slice[0].global_quantities.w_mhd`) -- each read the
        way `get_signal` reads it (`along` / `indices` addressing the leaf), so
        a phase cut and the figure of a signal are one read. The pure layer
        `VizAnalysis.phases` finds each signal's plateaus (its steady states)
        and cuts the shot along their edges, each interval labelled for the
        phase(s) it holds: `ramp_up`, `flat_top`, `current_down`, `current_off`,
        `disruption`, `aux_heating:<signal>`, `transition:<signal>`.

        The floors are relative to the current's own amplitude and left at
        their defaults: `flat_top_fraction` (0.8) is how high a held current is
        to be the flat-top, `disruption_floor` (0.2) how low to be off, and a
        fall from the first to the second in one step is the `disruption` (or
        `disruption_time`, the shot's own instant, when it is named). `power_on`
        is the level an auxiliary source is on at (a tenth of its amplitude
        left out, its off level being near zero). A signal flat or too short to
        hold a plateau is refused by name, the whole ask with it.

        When `figure_key` names a figure of curves the plateau boundaries -- the
        start and the end of every reported plateau, the shot's first plateau
        included -- are marked on it (capped, clear_event_marks takes them
        off), each in the colour of the signal it came from, so the current's
        plateaus are told apart from the auxiliary's on the same figure;
        `signal` limits the marks to the one of `signals` it names, so the
        current's curve carries the current's plateaus and not the
        auxiliary's, and a path it is not is refused by name. A window of
        panels -- a Table Plot View, a Stacked Plot View -- takes the same
        boundaries on every panel drawn along a clock, and one whose panels
        all run along another axis is refused with those axes named, since a
        boundary is an instant. When `name` is
        given the cut is also written as a self-contained HTML page in
        `~/.imasviz/reports`, with `comment` -- the words said about this cut
        -- under its title. The answer is the `segments` in time order, the
        per-signal `plateaus`, the shot `window`, and -- when a figure is
        named -- the `markers` laid on it and the `marker_signals` they came
        from.
        """
        from imasviz.VizAnalysis.phases import segment_phases

        if not isinstance(signals, (list, tuple)) or not signals:
            raise ValueError(
                '`signals` is the explicit list of IMAS leaves the shot is '
                'cut on -- the current, the auxiliary sources, W_MHD -- and '
                'none was named.')
        if signal is not None and figure_key is None:
            raise ValueError(
                'The signal "%s" limits the marks to one signal, and the '
                'marks sit on a figure: name the figure with `figure_key`, '
                'and the signal it is cut on among `signals`.' % signal)

        def say(percent, message, partial_data=None):
            if progress is not None:
                progress(int(percent), message, partial_data)

        say(5, 'the shot is cut on %d signal(s)' % len(signals))
        reads = []
        for position, path in enumerate(signals):
            say(5 + 40.0 * (position + 1) / len(signals),
                'reading %s' % path)
            x, y = self._readPhaseSignal(uri, str(path), along, indices)
            reads.append({'name': str(path), 't': x, 'v': y})
        say(50, 'the phases are cut along the plateaus of the signals')
        block = segment_phases(
            reads,
            disruption_time=disruption_time,
            power_on=power_on,
            flat_top_fraction=flat_top_fraction,
            disruption_floor=disruption_floor,
            step_fraction=step_fraction,
            error_plateau=error_plateau,
            min_plateau=min_plateau,
            dist_plateau=dist_plateau)
        answer = dict(block)
        self._logFor([uri],
                     'find_plasma_phases: %d phase(s) cut on %s over %g to '
                     '%g s, from %d signal(s): %s.'
                     % (len(block['segments']),
                        ', '.join(r['name'] for r in reads),
                        block['window'][0], block['window'][1],
                        len(reads),
                        ' | '.join(' '.join(s['labels']) or '-'
                                   for s in block['segments'][:6])))
        if figure_key is not None:
            _record, frame = self._windowForKey(figure_key)
            answer['figure'] = figure_key
            # the marks are the reported plateaus' edges, not the merged
            # segments' -- the segment merge swallows the head sliver into the
            # first plateau and would drop that plateau's start, so the mark
            # would not agree with the text -- and each is drawn in the
            # colour of the signal it came from, so the current's plateaus
            # are told apart from the auxiliary's on the same figure
            say(85, 'the plateau boundaries are marked on %s' % figure_key)
            answer['markers'] = self._addPhaseMarkers(frame, figure_key,
                                                       block['signals'],
                                                       signal=signal)
            marked = getattr(frame, '_phaseMarkersBySignal', None)
            answer['marker_signals'] = \
                list(marked) if isinstance(marked, dict) else []
        if name is not None:
            image = None
            if figure_key is not None:
                try:
                    image = self.screenshot(figure_key)
                except ValueError:
                    image = None
            out = self._namedReport(name, len(block['segments']))
            say(95, 'the cut is written as a report page')
            self._writePhasesReport(out, uri=uri, block=block,
                                    reads=reads, image=image,
                                    comment=comment)
            answer['saved_to'] = out
            self._logFor([uri],
                         'find_plasma_phases wrote %s: %d phase(s).'
                         % (out, len(block['segments'])))
        say(100, 'the phases of the shot are answered')
        return answer

    def _writePhasesReport(self, path, uri, block, reads, image,
                           comment=None):
        """The phase page: the segments in a table, the per-signal plateaus,
        the figure's picture when one is named, nothing to fetch -- on the
        page ``report_document`` writes.

        A plateau is listed per signal rather than once for the shot: which
        signal held the level is what makes a phase name mean something, and
        a phase the reader cannot trace back to a quantity is a label.
        """
        lo, hi = block['window']
        document = report.ReportDocument(
            'phases of the shot',
            '%s — %g to %g s · %d phase(s) · cut on %s'
            % (uri, lo, hi, len(block['segments']),
               ', '.join(r['name'] for r in reads)),
            heading='Phases of the shot', comment=comment)
        if image:
            document.image(image, alt='phases')
        document.section('Segments')
        document.table(['#', 'from', 'to', 'duration', 'phases'],
                       [[report.value(i), report.value(s['t0']),
                         report.value(s['t1']), report.value(s['duration']),
                         report.quantity(', '.join(s['labels']) or '—')]
                        for i, s in enumerate(block['segments'])])
        for sig in block['signals']:
            if not sig['plateaus']:
                continue
            document.section('Plateaus of %s' % sig['name'])
            document.table(['from', 'to', 'value', 'duration'],
                           [[report.value(p['t0']), report.value(p['t1']),
                             report.value(p['value']),
                             report.value(p['duration'])]
                            for p in sig['plateaus']])
        document.write(path)

    def events_report(self, uri, path, kind, threshold=None,
                      prominence=None, min_distance=None, direction=None,
                      hysteresis=None, along=None, indices=None,
                      figure_key=None, name=None, comment=None):
        """The events of one kind as a self-contained HTML report.

        The same read and the same detection detect_events uses -- nothing is
        detected from memory -- with the events in their own table, the
        period of their times, and the figure when one is named (the picture
        of it). The file lands under `~/.imasviz/reports` like the other
        reports, and a name that names a place, not a report, is refused by
        name. `comment`, when given, is the words said about these events:
        the page prints them under its title, labelled as what was said and
        not as what was read.
        """
        from imasviz.VizAnalysis.detect import detect

        x, y = self._readSignalForEvents(uri, path, along, indices)
        params = {}
        for pname, given in (('threshold', threshold),
                             ('prominence', prominence),
                             ('min_distance', min_distance),
                             ('direction', direction),
                             ('hysteresis', hysteresis)):
            if given is not None:
                params[pname] = given
        block = detect(kind, x, y, **params)

        image = None
        if figure_key is not None:
            try:
                image = self.screenshot(figure_key)
            except ValueError:
                image = None

        out = self._namedReport(name, block['count'])
        self._writeEventReport(out, kind=kind, uri=uri, leaf=path,
                               block=block, image=image, comment=comment)
        cases = [uri] + ([figure_key] if figure_key is not None else [])
        self._logFor(cases,
                     'events_report wrote %s: %d %s event(s) read off %s.'
                     % (out, block['count'], block['kind'], path))
        return {'saved_to': out, 'count': block['count'],
                'kind': block['kind']}

    def _writeEventReport(self, path, kind, uri, leaf, block, image,
                          comment=None):
        """The event report's own page: the events in a table, the period of
        their times, the image when there is one, and nothing to fetch -- on
        the page ``report_document`` writes.

        The two shapes of a row are what the two detections answer: a
        transition is a direction, a peak is a prominence. The period line
        under the table is what the events mean as a rhythm, not only as
        instants -- a count without a spacing is a list, not a period.
        """
        period = block['period']
        directions = kind in ('lh', 'l_h', 'mode', 'transition')
        rows = []
        for i, event in enumerate(block['events']):
            last = (report.value(event.get('direction', '')) if directions
                    else report.value(event.get('prominence')))
            rows.append([report.value(i), report.value(event['t']),
                         report.value(event['value']), last])
        document = report.ReportDocument(
            '%s events' % kind,
            '%s — %d event(s) · mean spacing %s s'
            % (uri, block['count'], report.shown(period['period_mean'])),
            heading='%s events read off %s' % (kind, leaf),
            comment=comment)
        if image:
            document.image(image, alt='%s events' % kind)
        document.table(['#', 'time', 'value',
                        'direction' if directions else 'prominence'], rows)
        document.note('count %d · span %s · mean %s · min %s · max %s · '
                      'rate %s Hz'
                      % (block['count'], report.shown(period['span']),
                         report.shown(period['period_mean']),
                         report.shown(period['period_min']),
                         report.shown(period['period_max']),
                         report.shown(period['mean_rate_hz'])))
        document.write(path)

    def spectrum(self, uri, path, n_peaks=None, band_low=None, band_high=None,
                 along=None, indices=None):
        """What the leaf's time series oscillates at, and where its power is.

        The read is the one `spectrum` is drawn from -- `get_signal`, the value
        a figure of the same leaf shows -- so the frequency read is the one the
        curve is. `n_peaks` is how many leading peaks come back (five); a band
        is two bounds, `band_low` and `band_high`, and a band asked for only one
        of them is refused by name; the share of the power in it is `band`.
        `along` and `indices` address the leaf the way `plot_one` and
        `get_signal` do.

        A flat series, or one too short to spread its power over a frequency,
        is refused the way the analysis layer says it, never a plausible-looking
        number.
        """
        from imasviz.VizAnalysis.spectra import band_power
        from imasviz.VizAnalysis.spectra import spectrum as ask

        if (band_low is None) != (band_high is None):
            present, absent = (('band_high', 'band_low')
                               if band_low is None else ('band_low', 'band_high'))
            raise ValueError(
                '%s is named with %s absent: a band is its two bounds, so name '
                'both or neither.' % (present, absent))
        # the read is the expensive half; the parameters that shape the
        # answer (how many peaks, which band, which element) ride in the key
        # so two asks that differ in one of them are two entries
        params = {'n_peaks': 5 if n_peaks is None else int(n_peaks),
                  'band_low': None if band_low is None else float(band_low),
                  'band_high': None if band_high is None else float(band_high),
                  'along': along, 'indices': indices}
        key = self._cacheKeyFor('spectrum', [path], uri=uri, params=params)
        answer = self._cacheGet(key)
        if answer is not None:
            answer['cache_key'] = key
            self._logFor([uri], 'spectrum: served from the cache (%s) for '
                         '%s.' % (key, path))
            return answer
        x, y = self._readCurveSignal(uri, path, along, indices)
        block = ask(x, y, n_peaks=params['n_peaks'])
        dominant = block['dominant']
        answer = dict(block)
        if band_low is not None and band_high is not None:
            answer['band'] = band_power(x, y, band_low, band_high)
        # the answer carries the key the store holds it under, so the next
        # ask -- plot(mode="values") above all -- can name it without going
        # back through inspect_cache to find it.
        answer['cache_key'] = key
        self._cachePut(key, answer, operation='spectrum', signals=[path],
                       uri=uri, params=params,
                       summary='dominant %g Hz' % dominant['frequency'])
        self._logFor([uri], 'spectrum: %s reads dominant %g Hz (period %g s), '
                     '%d peak(s) answered.'
                     % (path, dominant['frequency'],
                        dominant['period'] or -1.0, len(block['peaks'])))
        return answer

    def _windowSeries(self, x, y, t_start, t_end, path):
        """The part of one read that falls in the window the caller names.

        `t_start` / `t_end` are seconds on the read's own abscissa -- the
        clock the analysis reads on, the way `align` takes it. A window
        that holds fewer than two points of the series is refused by name,
        naming the span the series holds: a lag is read off at least two
        points, and a window asked of an axis that is not a clock answers
        an empty or wrong slice that this refusal is what names."""
        import numpy as np
        xa = np.asarray(x, dtype=float)
        lo = -np.inf if t_start is None else float(t_start)
        hi = np.inf if t_end is None else float(t_end)
        keep = (xa >= lo) & (xa <= hi)
        if keep.sum() < 2:
            raise ValueError(
                'the window [%s, %s] s holds %d point(s) of "%s": its axis '
                'spans [%g, %g]. A window names seconds on the clock the '
                'read runs on -- name the axis with `along`, or leave the '
                'window out.'
                % ('-inf' if t_start is None else t_start,
                   'inf' if t_end is None else t_end, int(keep.sum()),
                   path, float(xa.min()), float(xa.max())))
        return xa[keep], np.asarray(y, dtype=float)[keep]

    def cross_correlation(self, uri, path, path_b, along=None, indices=None,
                          indices_b=None, t_start=None, t_end=None):
        """How far `path_b` lags or leads `path`, and at what the two ring.

        Both reads are the ones a figure draws (`get_signal`, the value the two
        curves carry), so a pair the case does not hold at one length, or on two
        clocks, is refused the way the analysis says it, not a lag that would
        not mean one. The lag is in samples and in the time those samples are on
        the shared clock; the correlation is that of the peak; the shared
        frequency is the one the two agree to oscillate at.

        `t_start` / `t_end` name a window in seconds on the read's clock: both
        reads are sliced to it before the lag is read, so the correlation is
        the one of that window and not of the whole shot. The window rides in
        the cache key, so two windows are two entries. A window that holds
        fewer than two points of either series is refused by name, naming the
        span the series holds; a pair the two series do not share a clock
        with is refused the way `align` refuses it -- this gesture windows,
        it does not resample."""
        from imasviz.VizAnalysis.spectra import cross_correlation as ask

        # the two reads are the expensive half; the signals keep their
        # order in the key -- a correlation of A against B is not the key
        # of the correlation of B against A, the two lags being opposite
        params = {'along': along, 'indices': indices,
                  'indices_b': indices_b,
                  't_start': None if t_start is None else float(t_start),
                  't_end': None if t_end is None else float(t_end)}
        key = self._cacheKeyFor('correlation', [path, path_b], uri=uri,
                                params=params)
        answer = self._cacheGet(key)
        if answer is not None:
            answer['cache_key'] = key
            self._logFor([uri], 'cross_correlation: served from the cache '
                         '(%s).' % key)
            return answer
        x, y = self._readCurveSignal(uri, path, along, indices)
        xb, yb = self._readCurveSignal(uri, path_b, along, indices_b)
        windowed = t_start is not None or t_end is not None
        if windowed:
            x, y = self._windowSeries(x, y, t_start, t_end, path)
            xb, yb = self._windowSeries(xb, yb, t_start, t_end, path_b)
        answer = ask(x, y, xb, yb)
        answer['cache_key'] = key
        self._cachePut(key, answer, operation='correlation',
                       signals=[path, path_b], uri=uri, params=params,
                       summary='%s lags %s by %d sample(s)'
                       % (path_b, path, answer['lag_samples']))
        self._logFor(
            [uri], 'cross_correlation: %s lags %s by %d sample(s) '
            '(%g s), correlation %g, ringing together at %g Hz%s.'
            % (path_b, path, answer['lag_samples'],
               answer['lag_time'], answer['correlation'],
               answer['dominant_shared_frequency'],
               ' over the window [%s, %s] s'
               % ('-inf' if t_start is None else t_start,
                  'inf' if t_end is None else t_end) if windowed else ''))
        return answer

    def align_signals(self, uri, path, path_b, along=None, indices=None,
                      indices_b=None, dt_ms=None, t_start=None, t_end=None,
                      anti_alias=True):
        """Two leaves on one clock, and what they say of each other there.

        The pair `correlate` refuses when the two series are not on one
        clock: both are resampled on a single uniform grid -- the slower of
        the two native steps, or `dt_ms` when a step is named -- over the
        window they overlap (`t_start` / `t_end` narrow it, clamped to the
        overlap), a series significantly faster than that grid low-passed
        first unless `anti_alias` is off. The answer is the alignment's own
        facts (the span, the step, the point count, which series was
        filtered) plus the `correlate` read taken on the aligned pair, so
        the lag and the correlation are the ones of the common clock and
        not of either native one.

        Both reads are the ones a figure draws (`get_signal`, the value the
        two curves carry), so a pair the case does not hold is refused the
        way the rest of this group refuses it. The aligned arrays are not
        in the answer: what comes back is the grid and the numbers measured
        on it, and the curves themselves stay the two leaves' own, which a
        figure of either draws.
        """
        from imasviz.VizAnalysis.align import align_signals as align
        from imasviz.VizAnalysis.spectra import cross_correlation as ask

        # the two reads are the expensive half; the grid the pair is
        # resampled on is asked for by the parameters, and they ride in the
        # key so one grid's alignment does not answer another's
        anti = True if anti_alias is None else bool(anti_alias)
        params = {'dt_ms': None if dt_ms is None else float(dt_ms),
                  't_start': t_start, 't_end': t_end, 'anti_alias': anti,
                  'along': along, 'indices': indices,
                  'indices_b': indices_b}
        key = self._cacheKeyFor('align', [path, path_b], uri=uri,
                                params=params)
        answer = self._cacheGet(key)
        if answer is not None:
            answer['cache_key'] = key
            self._logFor([uri], 'align_signals: served from the cache (%s).'
                         % key)
            return answer
        x, y = self._readCurveSignal(uri, path, along, indices)
        xb, yb = self._readCurveSignal(uri, path_b, along, indices_b)
        block = align(x, y, xb, yb,
                      dt=None if dt_ms is None else float(dt_ms) / 1000.0,
                      t_start=t_start, t_end=t_end,
                      anti_alias=anti)
        answer = {'path': path, 'path_b': path_b,
                  't_start_s': block['t_start_s'],
                  't_end_s': block['t_end_s'],
                  'dt_ms': block['dt_s'] * 1000.0,
                  'fs_hz': block['fs_hz'],
                  'num_points': block['num_points'],
                  'native_fs_hz': block['native_fs_hz'],
                  'anti_aliased': block['anti_aliased'],
                  'correlation': ask(block['time'], block['y1'],
                                     block['time'], block['y2']),
                  'cache_key': key}
        self._cachePut(key, answer, operation='align',
                       signals=[path, path_b], uri=uri, params=params,
                       summary='[%g, %g] s at %g Hz'
                       % (answer['t_start_s'], answer['t_end_s'],
                          answer['fs_hz']))
        self._logFor(
            [uri], 'align_signals: %s and %s aligned on one clock '
            '[%g, %g] s at %g Hz (%d points, %s filtered); %s lags %s by '
            '%d sample(s) (%g s), correlation %g.'
            % (path, path_b, answer['t_start_s'], answer['t_end_s'],
               answer['fs_hz'], answer['num_points'],
               'both series' if all(block['anti_aliased'])
               else 'one series' if any(block['anti_aliased'])
               else 'no series',
               path_b, path, answer['correlation']['lag_samples'],
               answer['correlation']['lag_time'],
               answer['correlation']['correlation']))
        return answer

    def derivative(self, uri, path, along=None, indices=None,
                   figure_key=None):
        """The slope of one leaf's signal, and where it is steepest.

        The read is the one `get_signal` answers for the leaf -- the value a
        figure of the same leaf draws -- so the slope and the curve it is
        read off are one computation (`VizAnalysis.derivatives`). The answer
        carries the facts: the min, max, mean and rms of the slope, each
        extreme at the abscissa it happens at, the span and the sample count.
        The slope series itself is not in the answer -- `figure_key` names a
        curve figure and the slope is drawn on it, wearing the one palette the
        curve figures use; `curve_stats` and `export_curve` read numbers off
        the drawn curve. `along` and `indices` address the leaf the way
        `plot_one` and `get_signal` do.

        A series too short, or not on an increasing clock, is refused the way
        the analysis layer says it, never a plausible-looking number.
        """
        from imasviz.VizAnalysis.derivatives import derivative as ask

        x, y = self._readCurveSignal(uri, path, along, indices)
        block = ask(x, y)
        answer = {'path': path, 'method': block['method'],
                  'samples': block['samples'], 'span': block['span'],
                  'min': block['min'], 'at_min': block['at_min'],
                  'max': block['max'], 'at_max': block['at_max'],
                  'mean': block['mean'], 'rms': block['rms']}
        if figure_key is not None:
            answer['figure'] = self._drawDerivativeCurve(uri, x, y, path,
                                                         figure_key)
        self._logFor([uri], 'derivative: %s slopes from %g to %g per unit of '
                     'its axis (mean %g, rms %g), steepest at %g.'
                     % (path, block['min'], block['max'], block['mean'],
                        block['rms'], block['at_max']))
        return answer

    def _drawDerivativeCurve(self, uri, x, y, path, figure_key):
        """The slope of `path` drawn as a curve on the figure named, and the
        key it sits under.

        A figure that is not a curve figure is refused by name, because a
        slope is drawn on the axis it runs along and a picture window has no
        such axis; the trace wears the one palette the curve figures use,
        continuing the cycle where the figure left it, the way a slice draws
        and the way the coupling curves draw.
        """
        from imasviz.VizAnalysis.derivatives import slope
        from imasviz.VizGUI.VizPlot.QVizCurveColors import penFor
        _record, frame = self._windowForKey(figure_key)
        plot = getattr(frame, 'pgPlotWidget', None)
        if plot is None or not hasattr(plot, 'plot'):
            raise ValueError(
                'the window named "%s" is not a curve figure: a slope is '
                'drawn on the axis the series runs along, so name the figure '
                'a curve was drawn in.' % figure_key)
        xs, dy = slope(x, y)
        existing = len(getattr(getattr(plot, 'getPlotItem', lambda: None)()
                               , 'listDataItems', lambda: [])())
        plot.plot(xs, dy, name='d/dx of %s' % path, pen=penFor(existing))
        self._logFor([uri], 'derivative: the slope of %s is on %s.'
                     % (path, figure_key))
        return figure_key

    # ----------------------------------------------------------------- coupling
    #
    # windowed_coupling is the same question cross_correlation answers -- how
    # far one series is from the other -- in the window that resolves it, which
    # is what separates the slow drift of a coupling (plateau, ramp) from a
    # propagation delay that moves with time from an oscillation that locks and
    # unlocks. It reads the two signals the way get_signal reads them, so the
    # analysis and a figure of either signal are one read; the pure layer
    # VizAnalysis.coupling answers the numbers, and the coherence is drawn as
    # its own picture window, the one shape that has no leaf.

    def _figurePicture(self, figure_key):
        """The picture of a window for a report, or None when it cannot be
        taken: the shape the other reports keep, where a figure that is not
        there is left out rather than refused over."""
        if figure_key is None:
            return None
        try:
            return self.screenshot(figure_key)
        except ValueError:
            return None

    def _newCouplingFigure(self, figure_key=None, reuse=False):
        """The `CouplingImage:` window this picture is drawn into.

        Allocated through the api's own bookkeeping (`FigureKeyFor` against
        `figureframes`) because that is the one place a key is handed out that
        the *Windows* menu, its *Delete* sub-menu, the sessions and the
        screenshots read. `figure_key` is the key a session replay names, or
        the one the caller wants the picture in: `FigureKeyFor` honours it,
        refusing a key a live window already holds, so the picture comes back
        under the name asked rather than a new one. `reuse=True` says that key
        stands already and is to be drawn into, so the same window is returned
        and the key, the place on screen and the menu line stay put.
        """
        from imasviz.VizUtils import FigureTypes
        from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizArrayImagePlot \
            import QVizArrayImagePlot
        if reuse and figure_key is not None:
            frame = self.api.figureframes.get(figure_key)
            if frame is None:
                raise ValueError('the window named "%s" is not open: name a '
                                 'window that stands to draw its picture '
                                 'into.' % figure_key)
            if not isinstance(frame, QVizArrayImagePlot):
                raise ValueError(
                    'the window named "%s" is a %s, not the picture window a '
                    'coherence is drawn on: ask a new window instead of '
                    'drawing over it.' % (figure_key, type(frame).__name__))
            return frame
        key = self.api.FigureKeyFor(FigureTypes.COUPLINGPLOTTYPE, figure_key)
        frame = QVizArrayImagePlot(title=key)
        frame.figureKey = key
        self.api.figureframes[key] = frame
        return frame

    def _drawCouplingFigure(self, uri, block, path, path_b, figure_key,
                            reuse=False):
        """The coherence surface on its own window, and the key it sits under.

        The picture is the array as the read answers it -- its first index the
        frequency, its second the time -- dressed with the two axes it is read
        on. A window the read left empty is taken back, naming the refusal the
        read already gave, the way the other figures do.
        """
        import numpy as np
        frame = self._newCouplingFigure(figure_key, reuse)
        try:
            frame.plot(block['coherence'], x=block['time'],
                       y=block['frequencies_hz'],
                       title='coherence of %s against %s' % (path, path_b))
        except ValueError:
            if not reuse:
                self.api.DeleteFigure(figureKey=frame.figureKey)
            raise
        self.api.addPlotWidgetToMDI(frame)
        frame.show()
        self._logFor([uri], 'windowed_coupling: the coherence of %s against '
                     '%s is on %s.' % (path, path_b, frame.figureKey))
        return frame.figureKey

    def _drawCouplingCurves(self, uri, block, path, path_b, method, figure_key):
        """The rolling correlation, or the lag and its shift, drawn as curves
        on the curve figure named, and the key it sits under.

        A figure that is not a curve figure is refused by name, because a
        curve is drawn on the axis it runs along and a picture window has no
        such axis; the traces wear the one palette the curve figures use,
        continuing the cycle where the figure left it, the way a slice draws.
        """
        import numpy as np
        from imasviz.VizGUI.VizPlot.QVizCurveColors import penFor
        _record, frame = self._windowForKey(figure_key)
        plot = getattr(frame, 'pgPlotWidget', None)
        if plot is None or not hasattr(plot, 'plot'):
            raise ValueError(
                'the window named "%s" is not a curve figure: the coupling '
                'curves run on the axis they are read along, so name the '
                'figure a curve was drawn in.' % figure_key)
        x = block['time']
        existing = len(getattr(getattr(plot, 'getPlotItem', lambda: None)()
                               , 'listDataItems', lambda: [])())
        plot.plot(x, block['correlation'], name='%s vs %s' % (path, path_b),
                  pen=penFor(existing))
        if method == 'lag':
            existing = len(getattr(getattr(plot, 'getPlotItem', lambda: None)()
                                   , 'listDataItems', lambda: [])())
            plot.plot(x, block['optimal_lag'], name='lag of %s on %s'
                      % (path_b, path), pen=penFor(existing + 1))
        self._logFor([uri], 'windowed_coupling: the %s of %s against %s is '
                     'on %s.' % (method, path, path_b, figure_key))
        return figure_key

    def _writeCouplingReport(self, path, uri, block, method, path_a, path_b,
                             window, image, comment=None):
        """The coupling page: the numbers the method answers in a table, the
        picture of the coherence window when there is one, nothing to fetch --
        on the page ``report_document`` writes.

        One label per row rather than one column per method: the three methods
        answer different numbers, and a table that kept every column would
        hold three filled cells and eight dashes for each of them.
        """
        rows = []
        if method == 'rolling':
            rows.append(('valid fraction', block['valid_fraction']))
            rows.append(('most positive', block['max']))
            rows.append(('least positive', block['min']))
            rows.append(('window (samples)', block['window_samples']))
        elif method == 'lag':
            rows.append(('strongest |corr|', block['max_abs_correlation']))
            rows.append(('median lag (s)', block['median_lag']))
            rows.append(('window (samples)', block['window_samples']))
            rows.append(('lag band (ms)', block['max_lag']))
        else:
            peak = block['peak']
            rows.append(('peak coherence', peak['coherence']))
            rows.append(('at frequency (Hz)', peak['frequency']))
            rows.append(('at time (s)', peak['time']))
            rows.append(('phase (deg)', peak['phase_deg']))
            rows.append(('band (Hz)', '%g – %g' % tuple(block['freq_range'])))

        document = report.ReportDocument(
            '%s coupling' % method,
            '%s — %s against %s · window %g ms'
            % (uri, path_a, path_b, window), comment=comment)
        if image:
            document.image(image, alt='coupling')
        document.keyTable([(label, report.value(number))
                           for label, number in rows])
        document.write(path)

    def windowed_coupling(self, uri, path, path_b, method='rolling',
                          window_ms=80.0, max_lag_ms=None, freq_low=None,
                          freq_high=None, along=None, indices=None,
                          indices_b=None, figure_key=None, name=None,
                          comment=None, progress=None):
        """How the two series are coupled in the named window, by `method`.

        Both reads are the ones a figure draws (`get_signal`, the value the two
        curves carry), so a pair the case does not hold on one clock, or at one
        length, is refused the way `cross_correlation` refuses it, not a number
        that would not mean one. `method` says which read:

        * `"rolling"` -- how tightly the two track one another, in the window,
          high where they move together, a `NaN` where either is flat;
        * `"lag"` -- where the second sits against the first, the shift that
          makes them most alike (`max_lag_ms` the band either side of it);
        * `"coherence"` -- how locked the two are to one common oscillation,
          per frequency and per point (`freq_low` / `freq_high` the band),
          drawn as its own picture window.

        A method refuses a parameter it does not take, by name. `figure_key`
        names the window the answer is drawn on: `"rolling"` and `"lag"` draw
        their curves on a curve figure, `"coherence"` its picture into a
        `CouplingImage:` window (allocated when none is named). With `name`
        the answer is also written as a self-contained HTML page in
        `~/.imasviz/reports`, taking the picture of the coherence window when
        there is one. The answer is the numbers a report leads with and the
        figure they are drawn on -- never the arrays themselves.

        `progress` is the callback a surface watches the call with:
        `progress(percent, message, partial_data=None)`, `percent` an int
        from 0 to 100 -- the reads and the guard on their share, the
        computation mapped over the one the pure read reports, the drawing
        and the report after. It is never called when it is left out, and a
        refusal is the refusal: the reports stop where the raise stands.
        """
        from imasviz.VizAnalysis.coupling import (
            rolling_correlation, wavelet_coherence, windowed_lag)
        import numpy as np
        method = (method or 'rolling').strip().lower()
        if method not in ('rolling', 'lag', 'coherence'):
            raise ValueError('`method` is one of "rolling", "lag" or '
                             '"coherence"; it was %s.' % (method,))
        if method != 'lag' and max_lag_ms is not None:
            raise ValueError('`max_lag_ms` is the band the "lag" method '
                             'reads the shift over; the %s method does not '
                             'take it and refuses it, so it is left out.'
                             % method)
        if method != 'coherence' and (freq_low is not None
                                     or freq_high is not None):
            raise ValueError('`freq_low` and `freq_high` are the band the '
                             '"coherence" method reads; the %s method does '
                             'not take them, so they are left out.' % method)
        if method == 'coherence' and (freq_low is None) != (freq_high is None):
            present = 'freq_low' if freq_low is None else 'freq_high'
            raise ValueError('%s is named with the other bound absent: a '
                             'band is its two bounds, so name both or '
                             'neither.' % present)

        def say(percent, message, partial_data=None):
            if progress is not None:
                progress(int(percent), message, partial_data)

        def computeSay(percent, message, partial_data=None):
            # the pure read reports its own 0 to 100; the gesture maps it
            # over the share the computation holds, so the whole call moves
            # on one scale and never backwards.
            say(45 + percent * 0.43, message, partial_data)

        say(5, 'the windowed %s coupling is asked of %s against %s'
            % (method, path, path_b))

        # the block is what the cache keeps -- not the answer: a hit must
        # be able to draw the figure and write the report the first ask
        # drew them from, and both are made of the block's arrays. The
        # parameters that shape the block ride in the key.
        params = {'window_ms': None if window_ms is None else float(window_ms),
                  'max_lag_ms': None if max_lag_ms is None
                  else float(max_lag_ms),
                  'freq_low': None if freq_low is None else float(freq_low),
                  'freq_high': None if freq_high is None
                  else float(freq_high),
                  'along': along, 'indices': indices, 'indices_b': indices_b}
        operation = 'coupling_%s' % method
        key = self._cacheKeyFor(operation, [path, path_b], uri=uri,
                                params=params)
        block = self._cacheGet(key)
        if block is not None:
            say(50, 'the coupling block is served from the cache (%s)' % key,
                {'cache_key': key})
            self._logFor([uri], 'windowed_coupling: %s coupling served from '
                         'the cache (%s).' % (method, key))
        else:
            say(15, 'reading %s' % path)
            x, y = self._readCurveSignal(uri, path, along, indices)
            say(30, 'reading %s' % path_b)
            xb, yb = self._readCurveSignal(uri, path_b, along, indices_b)
            say(40, 'the two series are checked against one clock')
            if not np.array_equal(np.asarray(x, dtype=float),
                                  np.asarray(xb, dtype=float)):
                raise ValueError(
                    '%s and %s are read on two different clocks: a coupling '
                    'is read point for point, so the two run along the same '
                    'axis -- name it with `along` for both.'
                    % (path, path_b))
            say(45, 'the %s coupling is computed' % method)
            if method == 'rolling':
                block = rolling_correlation(x, y, yb, window=window_ms,
                                            progress=computeSay)
            elif method == 'lag':
                block = windowed_lag(x, y, yb, window=window_ms,
                                     max_lag=max_lag_ms, progress=computeSay)
            else:
                freq = None if freq_low is None else (freq_low, freq_high)
                block = wavelet_coherence(x, y, yb, window=window_ms,
                                          freq_range=freq,
                                          progress=computeSay)
            self._cachePut(key, block, operation=operation,
                           signals=[path, path_b], uri=uri, params=params,
                           summary='%s coupling, %s ms window'
                           % (method, window_ms))
            say(90, 'the %s coupling block is ready' % method)

        answer = {'method': method, 'path': path, 'path_b': path_b,
                  'window_ms': window_ms, 'cache_key': key}
        if method == 'rolling':
            answer.update({'valid_fraction': block['valid_fraction'],
                           'max': block['max'], 'min': block['min']})
        elif method == 'lag':
            answer.update({'max_abs_correlation': block['max_abs_correlation'],
                           'median_lag_s': block['median_lag']})
        else:
            answer.update({'peak': block['peak'],
                           'freq_range': block['freq_range']})

        figure_out = None
        image = None
        if method == 'coherence':
            say(93, 'the coherence picture is drawn')
            figure_out = self._drawCouplingFigure(uri, block, path, path_b,
                                                  figure_key)
        elif figure_key is not None:
            say(93, 'the coupling curves are drawn')
            figure_out = self._drawCouplingCurves(uri, block, path, path_b,
                                                  method, figure_key)
        if figure_out is not None:
            answer['figure'] = figure_out
            image = self._figurePicture(figure_out)

        if name is not None:
            say(98, 'the report is written')
            out = self._namedReport(name, len(block.get('time', [])))
            self._writeCouplingReport(out, uri=uri, block=block, method=method,
                                      path_a=path, path_b=path_b,
                                      window=window_ms, image=image,
                                      comment=comment)
            answer['saved_to'] = out
            self._logFor([uri], 'windowed_coupling: %s coupling of %s against '
                         '%s wrote %s.' % (method, path, path_b, out))
        say(100, 'the answer is ready')
        return answer

    def spectrum_report(self, uri, path, n_peaks=None, band_low=None,
                        band_high=None, along=None, indices=None, figure_key=None,
                        name=None, comment=None):
        """The spectral facts of a leaf's series as a self-contained HTML page.

        The same read and the same `spectrum` the facts run on -- nothing is
        read from memory -- with the leading peaks in a table, the band when one
        is named, and the picture of the figure when a curve figure is named.
        The file lands under `~/.imasviz/reports` like the other reports, with
        `comment` -- the words said about this spectrum -- under its title.
        """
        from imasviz.VizAnalysis.spectra import band_power
        from imasviz.VizAnalysis.spectra import spectrum as ask

        if (band_low is None) != (band_high is None):
            raise ValueError('a band is its two bounds, so name both or neither')
        x, y = self._readCurveSignal(uri, path, along, indices)
        block = ask(x, y, n_peaks=5 if n_peaks is None else int(n_peaks))
        band = band_power(x, y, band_low, band_high) \
            if (band_low is not None and band_high is not None) else None
        image = None
        if figure_key is not None:
            try:
                image = self.screenshot(figure_key)
            except ValueError:
                image = None
        out = self._namedReport(name, len(block['peaks']))
        self._writeSpectrumReport(out, uri=uri, leaf=path, block=block,
                                  band=band, figure_key=figure_key,
                                  image=image, comment=comment)
        cases = [uri] + ([figure_key] if figure_key is not None else [])
        self._logFor(cases, 'spectrum_report wrote %s: %s dominant %g Hz.'
                     % (out, path, block['dominant']['frequency']))
        return {'saved_to': out,
                'dominant_frequency': block['dominant']['frequency'],
                'peaks': len(block['peaks'])}

    def _writeSpectrumReport(self, path, uri, leaf, block, band,
                             figure_key, image, comment=None):
        """The spectrum page: the leading peaks in a table, the band when there
        is one, the figure's picture when it is named, nothing to fetch -- on
        the page ``report_document`` writes.

        The share of the power is spelled with three decimals, not ``%g``: the
        peaks are listed in order, and a reader comparing the third share to
        the fourth needs the digits, not two of them.
        """
        dominant = block['dominant']
        document = report.ReportDocument(
            'spectrum of %s' % leaf,
            '%s — dominant %s Hz (period %s s) · %d sample(s)'
            % (uri, report.shown(dominant['frequency']),
               report.shown(dominant['period']), block['samples']),
            comment=comment)
        if image:
            document.image(image, alt='figure')
        document.table(['#', 'frequency (Hz)', 'period (s)', 'power',
                        'share'],
                       [[report.value(i), report.value(peak['frequency']),
                         report.value(peak['period']),
                         report.value(peak['power']),
                         report.value(('%.3f' % peak['fraction'])
                                      if peak['fraction'] is not None
                                      else None)]
                        for i, peak in enumerate(block['peaks'])])
        foot = 'total power %s' % report.shown(block['total_power'])
        if band is not None:
            lo, hi = band['band']
            foot += (' · band %g—%g Hz holds %.1f%% of it'
                     % (lo, hi, 100.0 * band['fraction']))
        document.note(foot)
        document.write(path)

    def greenwald(self, uri, n_e_path, ip_path, area_path,
                  along=None, indices=None, indices_ip=None, indices_area=None):
        """The Greenwald fraction of a case, over the time the three read.

        `f_G` = `n_e / n_G`, with the Greenwald limit the standard gives,
        `n_G = (I_pl / A) x 1e20`, `I_pl` in mega-Ampere and `A` in square
        metre, so the ratio is metre-cubed. The three reads are the ones a
        figure draws -- `get_signal`, the value the three leaves show -- so a
        case that does not hold one, or holds the three at different lengths,
        is refused the way `cross_correlation` refuses a pair it cannot hold.
        The answer is the fraction, the limit, and the three leaves, so the
        numbers a physicist checks come from the case, not from this method.
        """
        from imasviz.VizAnalysis.spectra import greenwald_fraction as ask

        # the three reads are the expensive half; the answer is the three
        # numbers over the time they hold, and it is what the cache keeps
        params = {'along': along, 'indices': indices,
                  'indices_ip': indices_ip, 'indices_area': indices_area}
        key = self._cacheKeyFor('greenwald', [n_e_path, ip_path, area_path],
                                uri=uri, params=params)
        answer = self._cacheGet(key)
        if answer is not None:
            answer['cache_key'] = key
            self._logFor([uri], 'greenwald: served from the cache (%s).'
                         % key)
            return answer
        ne = self._readCurveSignal(uri, n_e_path, along, indices)
        ip = self._readCurveSignal(uri, ip_path, along, indices_ip)
        area = self._readCurveSignal(uri, area_path, along, indices_area)
        answer = ask(ne[1], ip[1], area[1])
        answer['n_e_path'] = n_e_path
        answer['ip_path'] = ip_path
        answer['area_path'] = area_path
        answer['cache_key'] = key
        limit = answer['greenwald_limit']
        frac = answer['greenwald_fraction']
        self._cachePut(key, answer, operation='greenwald',
                       signals=[n_e_path, ip_path, area_path], uri=uri,
                       params=params,
                       summary='f_G = %g over %d point(s)'
                       % (frac[0] if frac else -1.0, answer['points']))
        self._logFor([uri], 'greenwald: f_G = %g at t=%g, '
                     'n_G = %g (n_e=%s / n_G=%s x 1e20), on %d point(s).'
                     % (frac[0] if frac else -1.0,
                        ne[0][0] if ne[0] is not None and ne[0] else -1.0,
                        limit[0] if limit else -1.0,
                        n_e_path, area_path, answer['points']))
        return answer

    def describe_method(self, name=None):
        """How a number is made: the method card of one analysis read.

        The card is **read off the code that computes the read** -- the
        function's own docstring, its summary, its `Conventions:` and
        `References:` sections, its signature and where it stands
        (`VizAnalysis/methods.py` holds the registry) -- so the formula,
        the units, the sign of a lag and the alignment a correlation is
        taken on are answered by the read itself, and the documentation
        cannot drift from it: there is no second account beside it.
        `name` left out, the answer is the list of the methods with one
        line each; a name the registry does not hold is refused naming
        the names that are. No case, no window and no signal is asked
        for: the card answers with no case open.
        """
        from imasviz.VizAnalysis.methods import describe
        return describe(name)

    def _scalarCurve(self, name, uri, path, x, y):
        """The values of a curve read, with the path that named them, the stats
        finite and None-where-empty, and one log line naming the numbers."""
        y = list(y)
        finite = [v for v in y if v == v]
        answer = {
            name: y,
            'path': path,
            'points': len(y),
            'mean': (sum(finite) / len(finite)) if finite else None,
            'max': max(finite) if finite else None,
            'min': min(finite) if finite else None,
        }
        self._logFor([uri], '%s: %d point(s) read off %s; mean %s, max %s, '
                     'min %s.' % (name, len(y), path,
                                 '%g' % answer['mean'] if finite else '-',
                                 '%g' % answer['max'] if finite else '-',
                                 '%g' % answer['min'] if finite else '-'))
        return answer

    def beta_normal(self, uri, path=None, along=None, indices=None):
        """The case's normalized beta, over the time it is held.

        `path` is the leaf to read; the default is the one the equilibrium case
        keeps for it (`global_quantities.beta_normal`), but any path the case
        holds as a curve answers the same. The answer is the case's own number,
        spelled under its name, with its mean, peak and floor -- not a beta
        this method did. A case that does not hold the path is refused by name.
        """
        path = path or 'equilibrium.time_slice[0].global_quantities.beta_normal'
        x, y = self._readCurveSignal(uri, path, along, indices)
        return self._scalarCurve('beta_normal', uri, path, x, y)

    def total_pressure(self, uri, path=None, along=None, indices=None):
        """The case's total pressure p = n_e k_B T_e + n_i k_B T_i.

        `path` is the leaf to read; the default is the total (the one the
        equilibrium case keeps, `profiles_1d.pressure`) -- the case is the one
        that summed electrons and ions, and these two lines document that sum
        rather than pretend to have done it. A case that does not hold the path
        is refused by name, never a plausible-looking profile.
        """
        path = path or 'equilibrium.time_slice[0].profiles_1d.pressure'
        x, y = self._readCurveSignal(uri, path, along, indices)
        return self._scalarCurve('pressure', uri, path, x, y)

    def _shotValue(self, uri, path, at, which, along, indices):
        """The one value per shot the trend is asked of.

        `at` is the 0-based index into the curve `get_signal` answers;
        `which` is `'mean'`, `'max'`, or `'min'` over that curve. Name one
        or the other, not both: the shot values the caller asked for and
        the shot values the case holds are two different things, and the
        trend must not mix them.
        """
        payload = self.get_signal(uri, path, along=along, indices=indices)
        if not isinstance(payload, dict) or payload.get('kind') != 'curve':
            kind = payload.get('kind') if isinstance(payload, dict) \
                else type(payload).__name__
            raise ValueError(
                'shot %s answers %r for %s: a per-shot value is read off a '
                'curve the case draws along one axis -- name it with `along` '
                'and `indices` -- not a multi-array answer.'
                % (uri, kind, path))
        y = list(payload.get('y') or [])
        if not y:
            raise ValueError(
                'shot %s answers no value for %s: name the axis or element '
                'the case holds the leaf on.' % (uri, path))
        if at is not None:
            if isinstance(at, bool):
                raise ValueError('`at` is a 0-based index into the curve '
                                 'the shot answers, not a true/false flag.')
            if isinstance(at, str) and at.strip().isdigit():
                at = int(at.strip())
            if not isinstance(at, int):
                raise ValueError('`at` is a 0-based index into the curve '
                                 'the shot answers, got %r.' % (at,))
            if not (0 <= at < len(y)):
                raise ValueError(
                    'shot %s holds %d values for %s and at=%d is out of '
                    'range (0 to %d).' % (uri, len(y), path, at, len(y) - 1))
            value = float(y[at])
        else:
            which = (which or 'mean').strip().lower()
            if which not in ('mean', 'max', 'min'):
                raise ValueError('`which` is "mean", "max" or "min", '
                                 'got %r.' % (which,))
            finite = [v for v in y
                      if v is not None and isinstance(v, (int, float))
                      and v == v and abs(v) != float('inf')]
            if not finite:
                raise ValueError(
                    'shot %s answers no finite value for %s: the case does '
                    'not hold the leaf there, so there is no number to '
                    'take the trend on.' % (uri, path))
            if which == 'mean':
                value = sum(finite) / len(finite)
            elif which == 'max':
                value = max(finite)
            else:
                value = min(finite)
        return value

    def campaign(self, cases, path, at=None, which='mean',
                 along=None, indices=None):
        """The trend of a leaf, across a series of shots, in campaign order.

        `cases` is the list of shot URIs, in the order the campaign runs;
        `path` the leaf to read from each shot; `at` the 0-based index into
        the curve the shot answers, or `which` ('mean', 'max', 'min') over
        that curve -- one of the two, not both. The answer carries the
        per-shot values, the least-squares slope over the shot index, first
        to last, min/max and the shots they came from, and a direction.
        `cases` of one, a shot the case does not hold the leaf in, or a
        campaign of all-equal values refuses by name -- each in the words
        that mean it.
        """
        if not isinstance(cases, (list, tuple)):
            raise ValueError('`cases` is the list of shot URIs, in campaign '
                             'order, and %r is not one.' % (cases,))
        if len(cases) < 2:
            raise ValueError('a trend is asked of at least two shots; the '
                             'campaign holds %d.' % len(cases))
        if at is not None and which is not None and \
                which != 'mean':
            raise ValueError('name one of `at` or `which`: the shot-value '
                             'the curve answers and the shot-value the '
                             'caller asked for are two reads, and the trend '
                             'runs on one of them, not a mix of the two.')
        # a campaign has no one case: the key's shot word is the campaign's
        # own, the shot labels joined in campaign order, and the per-shot
        # reads -- the expensive half -- are what the cache keeps off the
        # second ask of the same campaign
        from imasviz.VizAgent.data_cache import shotLabelOf
        params = {'at': at,
                  'which': None if at is not None else (which or 'mean'),
                  'along': along, 'indices': indices}
        shot = '+'.join(shotLabelOf(uri) for uri in cases)
        key = self._cacheKeyFor('trend', [path], params=params, shot=shot)
        answer = self._cacheGet(key)
        if answer is not None:
            answer['cache_key'] = key
            self._logFor([r['uri'] for r in answer['rows']],
                         'campaign on %s: served from the cache (%s).'
                         % (path, key))
            return answer
        rows = []
        for uri in cases:
            value = self._shotValue(uri, path, at, which, along, indices)
            rows.append({'uri': uri, 'value': value})
        from imasviz.VizAnalysis.trend import trend as ask
        trend = ask([r['value'] for r in rows],
                    labels=[r['uri'] for r in rows])
        answer = {'path': path, 'rows': rows, 'trend': trend,
                  'cache_key': key}
        self._cachePut(key, answer, operation='trend', signals=[path],
                       shot=shot, params=params,
                       summary='%d shot(s), %s'
                       % (len(rows), trend['direction']))
        self._logFor([r['uri'] for r in rows],
                     'campaign on %s: %d shot(s) -- %s, change %g, '
                     'slope %g per shot, min %g at shot %d, max %g at '
                     'shot %d.'
                     % (path, len(rows), trend['direction'],
                        trend['change'], trend['slope'],
                        trend['min'], trend['argmin'],
                        trend['max'], trend['argmax']))
        return answer

    def campaign_report(self, cases, path, at=None, which='mean',
                        along=None, indices=None, name=None, comment=None):
        """The campaign answer, as a self-contained HTML page: the per-shot
        table, the trend, and the shape it makes across the shots. The file
        lands under `~/.imasviz/reports` like the other reports, with
        `comment` -- the words said about the campaign -- under its title."""
        answer = self.campaign(cases, path, at=at, which=which,
                               along=along, indices=indices)
        out = self._namedReport(name, len(answer['rows']))
        self._writeCampaignReport(out, leaf=path, rows=answer['rows'],
                                   trend=answer['trend'], comment=comment)
        self._logFor([r['uri'] for r in answer['rows']],
                     'campaign_report wrote %s: %s, %s over %d shot(s).'
                     % (out, path, answer['trend']['direction'],
                        len(answer['rows'])))
        return {'saved_to': out, 'trend': answer['trend']}

    def _writeCampaignReport(self, path, leaf, rows, trend, comment=None):
        """The campaign page: the per-shot table, the trend numbers, and the
        line the shot values make across the shots. Inline SVG, no fetch, on
        the page ``report_document`` writes.

        The picture is drawn here rather than captured, because a campaign has
        no one window to capture: the shape across the shots is the answer, and
        it is made of the same numbers the table under it spells out.
        """
        # one point per shot, across the width; values mapped to the height
        # on the campaign's own min/max so the line shows the shape, even
        # where the shots cluster
        vmin, vmax = float(trend['min']), float(trend['max'])
        span = (vmax - vmin) or 1.0
        width, height, pad = 340, 120, 16
        n = len(rows)
        step_x = (width - 2 * pad) / max(1, n - 1)
        step_y = (height - 2 * pad) / span
        points = []
        dots = []
        for i, r in enumerate(rows):
            x = pad + i * step_x
            y = pad + (vmax - float(r['value'])) * step_y
            points.append(('%g %g' % (x, y)))
            dots.append('<circle cx="%g" cy="%g" r="2.5"/>' % (x, y))
        document = report.ReportDocument(
            'campaign of %s' % leaf,
            '%d shot(s) · %s · change %s · slope %s/shot · min %s (shot %d) · '
            'max %s (shot %d)'
            % (len(rows), trend['direction'], report.shown(trend['change']),
               report.shown(trend['slope']), report.shown(trend['min']),
               trend['argmin'], report.shown(trend['max']), trend['argmax']),
            comment=comment)
        document.raw(
            '\n'.join([
                '<svg width="%d" height="%d" role="img" '
                'aria-label="the trend of %s across the campaign">'
                % (width, height, report.escape(leaf)),
                '<line x1="%g" y1="%g" x2="%g" y2="%g" '
                'stroke="#dde3e7" stroke-width="1"/>'
                % (pad, height - pad, width - pad, height - pad),
                '<polyline fill="none" stroke="#3a707a" stroke-width="1.5" '
                'points="%s"/>' % ' '.join(points),
                ' '.join(dots),
                '</svg>']))
        document.table(['shot', 'value', 'uri'],
                       [[report.value(i), report.value(r['value']),
                         report.quantity(r['uri'])]
                        for i, r in enumerate(rows)])
        document.write(path)

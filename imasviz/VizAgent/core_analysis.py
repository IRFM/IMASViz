# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The analysis gestures of one IMASViz session: events, spectra, physics cuts and campaigns.

Detect events on one curve, report the spectrum and cross-correlate two, the physics cuts of a campaign, and the HTML reports of each. Everything is read off the same curves the figures draw.
"""

from imasviz.VizAgent.core import EVENT_MARKER_CAP, _REPORT_CSS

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
        """The event marks on a curve figure: one vertical per event, capped.

        A mark is a pyqtgraph InfiniteLine on the abscissa the curve runs
        along; the frame holds the set so clear_event_marks takes them off.
        More than the cap is refused by name, because dozens of lines are a
        wall across the curve, and the report is the shape that many events
        want.
        """
        import pyqtgraph as pg

        events = block['events']
        if len(events) > EVENT_MARKER_CAP:
            raise ValueError(
                'The signal holds %d %s event(s): a figure carries at most '
                '%d marks, and past that the lines are a wall -- the report '
                'is the shape that many want.'
                % (len(events), block['kind'], EVENT_MARKER_CAP))
        plot = getattr(frame, 'pgPlotWidget', None)
        if plot is None or not hasattr(plot, 'addItem'):
            raise ValueError(
                'The window "%s" is not a curve figure: a mark sits on the '
                'axis a curve was drawn along, so name the figure a curve '
                'was drawn in.' % figure_key)
        pen = pg.mkPen((255, 122, 40), width=2)
        markers = []
        for event in events:
            line = pg.InfiniteLine(pos=float(event['t']), angle=90,
                                   pen=pen, movable=False)
            plot.addItem(line)
            markers.append(line)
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

        When `figure_key` names a curve figure, the events are marked on it
        (capped; clear_event_marks takes the marks off). A figure that is
        not a curve figure, or a leaf the read answers as more than one
        axis, is refused by name.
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
        self._logFor([uri],
                     'detect_events: %d %s event(s) read off %s (the mean '
                     'spacing is %s s).'
                     % (block['count'], block['kind'], path,
                        block['period']['period_mean']))
        answer = dict(block)
        if figure_key is not None:
            _record, frame = self._windowForKey(figure_key)
            answer['figure'] = figure_key
            answer['markers'] = self._addEventMarkers(frame, figure_key,
                                                       block)
        return answer

    def clear_event_marks(self, figure_key, signal=None):
        """The marks off a curve figure: the event marks detect_events put
        there, or the phase markers find_plasma_phases did.

        Without `signal` every mark on the figure goes. With it, only the
        markers of the phase markers' signal the cut marked -- the current's,
        and not the auxiliary's, when that is what was asked -- and the rest
        stay. A signal the figure never marked is refused by name, and
        leaving the signal out is the take-every mark off. Safe to call when
        the figure holds no such marks: it answers the number it took off,
        zero in that case. A figure that is not in the session is refused the
        way the rest of the window gestures refuse.
        """
        record, frame = self._windowForKey(figure_key)
        plot = getattr(frame, 'pgPlotWidget', None)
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
            if plot is not None:
                for line in markers:
                    try:
                        plot.removeItem(line)
                    except Exception:
                        pass
            del by_signal[str(signal)]
            frame._eventMarkers = [
                line for line in getattr(frame, '_eventMarkers', None) or []
                if line not in markers]
        else:
            markers = list(getattr(frame, '_eventMarkers', None) or [])
            if plot is not None:
                for line in markers:
                    try:
                        plot.removeItem(line)
                    except Exception:
                        pass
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
        """The plateau boundaries on a curve figure, each worn by the signal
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
        mark sits. The marks are held on the frame -- the flat set, and by
        signal -- so clear_event_marks can take them off, one signal or all,
        and the count is capped the way events are, a wall of lines being the
        report's shape."""
        import pyqtgraph as pg

        plot = getattr(frame, 'pgPlotWidget', None)
        if plot is None or not hasattr(plot, 'addItem'):
            raise ValueError(
                'The window "%s" is not a curve figure: a boundary sits on '
                'the axis a curve was drawn along, so name the figure a '
                'curve was drawn in.' % figure_key)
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
            for t in edges:
                line = pg.InfiniteLine(pos=float(t), angle=90, pen=pen,
                                       movable=False)
                plot.addItem(line)
                lines.append(line)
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
                           signal=None, figure_key=None, name=None):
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

        When `figure_key` names a curve figure the plateau boundaries -- the
        start and the end of every reported plateau, the shot's first plateau
        included -- are marked on it (capped, clear_event_marks takes them
        off), each in the colour of the signal it came from, so the current's
        plateaus are told apart from the auxiliary's on the same figure;
        `signal` limits the marks to the one of `signals` it names, so the
        current's curve carries the current's plateaus and not the
        auxiliary's, and a path it is not is refused by name. When `name` is
        given the cut is also written as a self-contained HTML page in
        `~/.imasviz/reports`. The answer is the `segments` in time order, the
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
        reads = []
        for path in signals:
            x, y = self._readPhaseSignal(uri, str(path), along, indices)
            reads.append({'name': str(path), 't': x, 'v': y})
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
            self._writePhasesReport(out, uri=uri, block=block,
                                    reads=reads, image=image)
            answer['saved_to'] = out
            self._logFor([uri],
                         'find_plasma_phases wrote %s: %d phase(s).'
                         % (out, len(block['segments'])))
        return answer

    def _writePhasesReport(self, path, uri, block, reads, image):
        """The phase page: the segments in a table, the per-signal plateaus,
        the figure's picture when one is named, nothing to fetch -- the shape
        the other reports keep, in the same little style."""
        import base64
        import html

        def show(value):
            if value is None:
                return '—'
            return ('%g' % float(value)) if isinstance(value, float) \
                else str(value)

        lo, hi = block['window']
        parts = [
            '<!doctype html>',
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>%s</title><style>%s</style></head><body>' % (
                html.escape('phases of the shot'), _REPORT_CSS),
            '<h1>Phases of the shot</h1>',
            '<p class="sub">%s — %g to %g s · %d phase(s) · cut on %s</p>'
            % (html.escape(uri), lo, hi, len(block['segments']),
               html.escape(', '.join(r['name'] for r in reads))),
        ]
        if image:
            parts.append(
                '<img alt="phases" src="data:image/png;base64,%s">' %
                base64.b64encode(image).decode('ascii'))
        parts.append('<h2>Segments</h2>')
        parts.append('<table>')
        parts.append('<tr><th>#</th><th>from</th><th>to</th>'
                     '<th>duration</th><th>phases</th></tr>')
        for i, s in enumerate(block['segments']):
            parts.append(
                '<tr><td class="s">%d</td><td class="s">%s</td>'
                '<td class="s">%s</td><td class="s">%s</td>'
                '<td class="q">%s</td></tr>'
                % (i, self._num(s['t0']), self._num(s['t1']),
                   self._num(s['duration']),
                   html.escape(', '.join(s['labels']) or '—')))
        parts.append('</table>')
        for sig in block['signals']:
            if not sig['plateaus']:
                continue
            parts.append('<h2>Plateaus of %s</h2>'
                         % html.escape(sig['name']))
            parts.append('<table>')
            parts.append('<tr><th>from</th><th>to</th><th>value</th>'
                         '<th>duration</th></tr>')
            for p in sig['plateaus']:
                parts.append(
                    '<tr><td class="s">%s</td><td class="s">%s</td>'
                    '<td class="s">%s</td><td class="s">%s</td></tr>'
                    % (self._num(p['t0']), self._num(p['t1']),
                       self._num(p['value']), self._num(p['duration'])))
            parts.append('</table>')
        parts.append('</body></html>')
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write('\n'.join(parts))
        except OSError as error:
            raise ValueError('the report could not be written to %s: %s'
                             % (path, error))

    def events_report(self, uri, path, kind, threshold=None,
                      prominence=None, min_distance=None, direction=None,
                      hysteresis=None, along=None, indices=None,
                      figure_key=None, name=None):
        """The events of one kind as a self-contained HTML report.

        The same read and the same detection detect_events uses -- nothing is
        detected from memory -- with the events in their own table, the
        period of their times, and the figure when one is named (the picture
        of it). The file lands under `~/.imasviz/reports` like the other
        reports, and a name that names a place, not a report, is refused by
        name.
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
                               block=block, image=image)
        cases = [uri] + ([figure_key] if figure_key is not None else [])
        self._logFor(cases,
                     'events_report wrote %s: %d %s event(s) read off %s.'
                     % (out, block['count'], block['kind'], path))
        return {'saved_to': out, 'count': block['count'],
                'kind': block['kind']}

    def _writeEventReport(self, path, kind, uri, leaf, block, image):
        """The event report's own page: the events in a table, the period of
        their times, the image when there is one, and nothing to fetch --
        the shape the other reports keep, in the same little style."""
        import base64
        import html

        period = block['period']

        if kind in ('lh', 'l_h', 'mode', 'transition'):
            header = ('<tr><th>#</th><th>time</th><th>value</th>'
                      '<th>direction</th></tr>')

            def row(i, event):
                return (
                    '<tr><td class="s">%d</td><td class="s">%s</td>'
                    '<td class="s">%s</td><td class="s">%s</td></tr>'
                    % (i, self._num(event['t']), self._num(event['value']),
                       html.escape(str(event.get('direction', '')))))
        else:
            header = ('<tr><th>#</th><th>time</th><th>value</th>'
                      '<th>prominence</th></tr>')

            def row(i, event):
                return (
                    '<tr><td class="s">%d</td><td class="s">%s</td>'
                    '<td class="s">%s</td><td class="s">%s</td></tr>'
                    % (i, self._num(event['t']), self._num(event['value']),
                       self._num(event.get('prominence'))))

        def show(value):
            if value is None:
                return '—'
            return ('%g' % float(value)) if isinstance(value, float) \
                else str(value)

        parts = [
            '<!doctype html>',
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>%s</title><style>%s</style></head><body>' % (
                html.escape('%s events' % kind), _REPORT_CSS),
            '<h1>%s</h1>' % html.escape('%s events read off %s' % (kind, leaf)),
            '<p class="sub">%s — %d event(s) · mean spacing %s s</p>' % (
                html.escape(uri), block['count'],
                show(period['period_mean'])),
        ]
        if image:
            parts.append(
                '<img alt="%s events" src="data:image/png;base64,%s">' % (
                    html.escape(kind),
                    base64.b64encode(image).decode('ascii')))
        parts.append('<table>')
        parts.append(header)
        for i, event in enumerate(block['events']):
            parts.append(row(i, event))
        parts.append('</table>')
        parts.append(
            '<p class="sub">count %d · span %s · mean %s · min %s · '
            'max %s · rate %s Hz</p>'
            % (block['count'], show(period['span']),
               show(period['period_mean']), show(period['period_min']),
               show(period['period_max']), show(period['mean_rate_hz'])))
        parts.append('</body></html>')
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write('\n'.join(parts))
        except OSError as error:
            raise ValueError('The report could not be written to %s: %s'
                             % (path, error))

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
        x, y = self._readCurveSignal(uri, path, along, indices)
        block = ask(x, y, n_peaks=5 if n_peaks is None else int(n_peaks))
        dominant = block['dominant']
        answer = dict(block)
        if band_low is not None and band_high is not None:
            answer['band'] = band_power(x, y, band_low, band_high)
        self._logFor([uri], 'spectrum: %s reads dominant %g Hz (period %g s), '
                     '%d peak(s) answered.'
                     % (path, dominant['frequency'],
                        dominant['period'] or -1.0, len(block['peaks'])))
        return answer

    def cross_correlation(self, uri, path, path_b, along=None, indices=None,
                          indices_b=None):
        """How far `path_b` lags or leads `path`, and at what the two ring.

        Both reads are the ones a figure draws (`get_signal`, the value the two
        curves carry), so a pair the case does not hold at one length, or on two
        clocks, is refused the way the analysis says it, not a lag that would
        not mean one. The lag is in samples and in the time those samples are on
        the shared clock; the correlation is that of the peak; the shared
        frequency is the one the two agree to oscillate at.
        """
        from imasviz.VizAnalysis.spectra import cross_correlation as ask

        x, y = self._readCurveSignal(uri, path, along, indices)
        xb, yb = self._readCurveSignal(uri, path_b, along, indices_b)
        answer = ask(x, y, xb, yb)
        self._logFor([uri], 'cross_correlation: %s lags %s by %d sample(s) '
                     '(%g s), correlation %g, ringing together at %g Hz.'
                     % (path_b, path, answer['lag_samples'],
                        answer['lag_time'], answer['correlation'],
                        answer['dominant_shared_frequency']))
        return answer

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
                             window, image):
        """The coupling page: the numbers the method answers in a table, the
        picture of the coherence window when there is one, nothing to fetch --
        the shape the other reports keep, in the same little style."""
        import base64
        import html
        import numpy as np

        def show(value):
            if value is None:
                return '—'
            if isinstance(value, float):
                return '%g' % value
            return str(value)

        rows = []
        if method == 'rolling':
            rows.append(('valid fraction', show(block['valid_fraction'])))
            rows.append(('most positive', show(block['max'])))
            rows.append(('least positive', show(block['min'])))
            rows.append(('window (samples)', show(block['window_samples'])))
        elif method == 'lag':
            rows.append(('strongest |corr|', show(block['max_abs_correlation'])))
            rows.append(('median lag (s)', show(block['median_lag'])))
            rows.append(('window (samples)', show(block['window_samples'])))
            rows.append(('lag band (ms)', show(block['max_lag'])))
        else:
            peak = block['peak']
            rows.append(('peak coherence', show(peak['coherence'])))
            rows.append(('at frequency (Hz)', show(peak['frequency'])))
            rows.append(('at time (s)', show(peak['time'])))
            rows.append(('phase (deg)', show(peak['phase_deg'])))
            rows.append(('band (Hz)', '%g – %g' % tuple(block['freq_range'])))

        parts = [
            '<!doctype html>',
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>%s</title><style>%s</style></head><body>' % (
                html.escape('%s coupling' % method), _REPORT_CSS),
            '<h1>%s coupling</h1>' % html.escape(method),
            '<p class="sub">%s — %s against %s · window %g ms</p>' % (
                html.escape(uri), html.escape(path_a), html.escape(path_b),
                window),
        ]
        if image:
            parts.append(
                '<img alt="coupling" src="data:image/png;base64,%s">' %
                base64.b64encode(image).decode('ascii'))
        parts.append('<table>')
        for label, value in rows:
            parts.append('<tr><th>%s</th><td class="s">%s</td></tr>'
                         % (html.escape(label), value))
        parts.append('</table>')
        parts.append('</body></html>')
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write('\n'.join(parts))
        except OSError as error:
            raise ValueError('the coupling report could not be written to %s: '
                             '%s' % (path, error))

    def windowed_coupling(self, uri, path, path_b, method='rolling',
                          window_ms=80.0, max_lag_ms=None, freq_low=None,
                          freq_high=None, along=None, indices=None,
                          indices_b=None, figure_key=None, name=None):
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

        x, y = self._readCurveSignal(uri, path, along, indices)
        xb, yb = self._readCurveSignal(uri, path_b, along, indices_b)
        if not np.array_equal(np.asarray(x, dtype=float),
                              np.asarray(xb, dtype=float)):
            raise ValueError(
                '%s and %s are read on two different clocks: a coupling is '
                'read point for point, so the two run along the same axis -- '
                'name it with `along` for both.' % (path, path_b))

        if method == 'rolling':
            block = rolling_correlation(x, y, yb, window=window_ms)
        elif method == 'lag':
            block = windowed_lag(x, y, yb, window=window_ms,
                                 max_lag=max_lag_ms)
        else:
            freq = None if freq_low is None else (freq_low, freq_high)
            block = wavelet_coherence(x, y, yb, window=window_ms,
                                      freq_range=freq)

        answer = {'method': method, 'path': path, 'path_b': path_b,
                  'window_ms': window_ms}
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
            figure_out = self._drawCouplingFigure(uri, block, path, path_b,
                                                  figure_key)
        elif figure_key is not None:
            figure_out = self._drawCouplingCurves(uri, block, path, path_b,
                                                  method, figure_key)
        if figure_out is not None:
            answer['figure'] = figure_out
            image = self._figurePicture(figure_out)

        if name is not None:
            out = self._namedReport(name, len(block.get('time', [])))
            self._writeCouplingReport(out, uri=uri, block=block, method=method,
                                      path_a=path, path_b=path_b,
                                      window=window_ms, image=image)
            answer['saved_to'] = out
            self._logFor([uri], 'windowed_coupling: %s coupling of %s against '
                         '%s wrote %s.' % (method, path, path_b, out))
        return answer

    def spectrum_report(self, uri, path, n_peaks=None, band_low=None,
                        band_high=None, along=None, indices=None, figure_key=None,
                        name=None):
        """The spectral facts of a leaf's series as a self-contained HTML page.

        The same read and the same `spectrum` the facts run on -- nothing is
        read from memory -- with the leading peaks in a table, the band when one
        is named, and the picture of the figure when a curve figure is named.
        The file lands under `~/.imasviz/reports` like the other reports.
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
                                  image=image)
        cases = [uri] + ([figure_key] if figure_key is not None else [])
        self._logFor(cases, 'spectrum_report wrote %s: %s dominant %g Hz.'
                     % (out, path, block['dominant']['frequency']))
        return {'saved_to': out,
                'dominant_frequency': block['dominant']['frequency'],
                'peaks': len(block['peaks'])}

    def _writeSpectrumReport(self, path, uri, leaf, block, band,
                             figure_key, image):
        """The spectrum page: the leading peaks in a table, the band when there
        is one, the figure's picture when it is named, nothing to fetch -- the
        shape the other reports keep, in the same little style."""
        import base64
        import html

        def show(value):
            if value is None:
                return '—'
            return ('%g' % float(value)) if isinstance(value, float) \
                else str(value)

        dominant = block['dominant']
        parts = [
            '<!doctype html>',
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>%s</title><style>%s</style></head><body>' % (
                html.escape('spectrum of %s' % leaf), _REPORT_CSS),
            '<h1>%s</h1>' % html.escape('spectrum of %s' % leaf),
            '<p class="sub">%s — dominant %s Hz (period %s s) · '
            '%d sample(s)</p>'
            % (html.escape(uri), show(dominant['frequency']),
               show(dominant['period']), block['samples']),
        ]
        if image:
            parts.append(
                '<img alt="figure" src="data:image/png;base64,%s">' %
                base64.b64encode(image).decode('ascii'))
        parts.append('<table>')
        parts.append('<tr><th>#</th><th>frequency (Hz)</th><th>period (s)</th>'
                     '<th>power</th><th>share</th></tr>')
        for i, peak in enumerate(block['peaks']):
            parts.append(
                '<tr><td class="s">%d</td><td class="s">%s</td>'
                '<td class="s">%s</td><td class="s">%s</td>'
                '<td class="s">%s</td></tr>'
                % (i, self._num(peak['frequency']), self._num(peak['period']),
                   self._num(peak['power']),
                   ('%.3f' % peak['fraction']) if peak['fraction'] is not None
                   else '—'))
        parts.append('</table>')
        foot = 'total power %s' % show(block['total_power'])
        if band is not None:
            lo, hi = band['band']
            foot += (' · band %g—%g Hz holds %.1f%% of it'
                     % (lo, hi, 100.0 * band['fraction']))
        parts.append('<p class="sub">%s</p>' % foot)
        parts.append('</body></html>')
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write('\n'.join(parts))
        except OSError as error:
            raise ValueError('The report could not be written to %s: %s'
                             % (path, error))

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

        ne = self._readCurveSignal(uri, n_e_path, along, indices)
        ip = self._readCurveSignal(uri, ip_path, along, indices_ip)
        area = self._readCurveSignal(uri, area_path, along, indices_area)
        answer = ask(ne[1], ip[1], area[1])
        answer['n_e_path'] = n_e_path
        answer['ip_path'] = ip_path
        answer['area_path'] = area_path
        limit = answer['greenwald_limit']
        frac = answer['greenwald_fraction']
        self._logFor([uri], 'greenwald: f_G = %g at t=%g, '
                     'n_G = %g (n_e=%s / n_G=%s x 1e20), on %d point(s).'
                     % (frac[0] if frac else -1.0,
                        ne[0][0] if ne[0] is not None and ne[0] else -1.0,
                        limit[0] if limit else -1.0,
                        n_e_path, area_path, answer['points']))
        return answer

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
        rows = []
        for uri in cases:
            value = self._shotValue(uri, path, at, which, along, indices)
            rows.append({'uri': uri, 'value': value})
        from imasviz.VizAnalysis.trend import trend as ask
        trend = ask([r['value'] for r in rows],
                    labels=[r['uri'] for r in rows])
        self._logFor([r['uri'] for r in rows],
                     'campaign on %s: %d shot(s) -- %s, change %g, '
                     'slope %g per shot, min %g at shot %d, max %g at '
                     'shot %d.'
                     % (path, len(rows), trend['direction'],
                        trend['change'], trend['slope'],
                        trend['min'], trend['argmin'],
                        trend['max'], trend['argmax']))
        return {'path': path, 'rows': rows, 'trend': trend}

    def campaign_report(self, cases, path, at=None, which='mean',
                        along=None, indices=None, name=None):
        """The campaign answer, as a self-contained HTML page: the per-shot
        table, the trend, and the shape it makes across the shots. The file
        lands under `~/.imasviz/reports` like the other reports."""
        answer = self.campaign(cases, path, at=at, which=which,
                               along=along, indices=indices)
        out = self._namedReport(name, len(answer['rows']))
        self._writeCampaignReport(out, leaf=path, rows=answer['rows'],
                                   trend=answer['trend'])
        self._logFor([r['uri'] for r in answer['rows']],
                     'campaign_report wrote %s: %s, %s over %d shot(s).'
                     % (out, path, answer['trend']['direction'],
                        len(answer['rows'])))
        return {'saved_to': out, 'trend': answer['trend']}

    def _writeCampaignReport(self, path, leaf, rows, trend):
        """The campaign page: the per-shot table, the trend numbers, and the
        line the shot values make across the shots. Inline SVG, no fetch, the
        same little style the other reports wear."""
        import html

        def show(value):
            return ('%g' % float(value)) if isinstance(value, float) \
                else str(value)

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
        parts = [
            '<!doctype html>',
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, '
            'initial-scale=1">',
            '<title>%s</title><style>%s</style></head><body>' % (
                html.escape('campaign of %s' % leaf), _REPORT_CSS),
            '<h1>%s</h1>' % html.escape('campaign of %s' % leaf),
            '<p class="sub">%d shot(s) · %s · change %s · slope %s/shot · '
            'min %s (shot %d) · max %s (shot %d)</p>'
            % (len(rows), trend['direction'], show(trend['change']),
               show(trend['slope']), show(trend['min']), trend['argmin'],
               show(trend['max']), trend['argmax']),
            '<svg width="%d" height="%d" role="img" '
            'aria-label="the trend of %s across the campaign">'
            % (width, height, html.escape(leaf)),
            '<line x1="%g" y1="%g" x2="%g" y2="%g" '
            'stroke="#dde3e7" stroke-width="1"/>'
            % (pad, height - pad, width - pad, height - pad),
            '<polyline fill="none" stroke="#3a707a" stroke-width="1.5" '
            'points="%s"/>' % ' '.join(points),
            ' '.join(dots),
            '</svg>',
            '<table>',
            '<tr><th>shot</th><th>value</th><th>uri</th></tr>',
        ]
        for i, r in enumerate(rows):
            parts.append('<tr><td class="s">%d</td><td class="s">%s</td>'
                         '<td class="q">%s</td></tr>'
                         % (i, show(r['value']), html.escape(r['uri'])))
        parts.append('</table>')
        parts.append('</body></html>')
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write('\n'.join(parts))
        except OSError as error:
            raise ValueError('the report could not be written to %s: %s'
                             % (path, error))

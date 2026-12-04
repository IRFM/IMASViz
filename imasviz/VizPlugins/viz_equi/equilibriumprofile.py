# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The equilibrium overlaid with a quantity, and that quantity over flux and time.

Where `equilibriumsurfaces` draws the flux surfaces of the read and its radial
profiles, this plugin draws the read as a **quantity**: the equilibrium's flux
surfaces of one slice, each level coloured by the quantity at that level, beside
its ``(normalised flux, time)`` field. The two panels read the quantity off the
same normalised flux and the same colour scale, which is what keeps a level of
the overlay and a row of the field that stand for one value wearing one colour.

Three lines, one per quantity, offered on the `equilibrium` branch and refused by
name on any other. A quantity is a line of its own rather than one line that asks,
because the stamp a session writes and the entry it reads off are the quantity: a
line that opens a question of which quantity would be a question a restore has no
one to answer, and a session must put the window back under the quantity it saved.
The quantities the case does not hold are the named refusal of the read the line
runs, not a window that holds two empties.
"""

from imasviz.VizPlugins.VizPlugin import (IDS, QVizPluginAction,
                                          QVizPluginScope, QVizPluginWindow,
                                          VizPlugin)


class equilibriumprofile(VizPlugin):
    """One quantity of the equilibrium, over the geometry and over time."""

    IDS = 'equilibrium'
    PLUGIN_NAME = 'equilibriumprofile'

    def __init__(self):
        # Offered on the `equilibrium` IDS only; nowhere else earns a line,
        # because the overlay stands on the equilibrium's own geometry.
        self.SCOPE = QVizPluginScope(IDS, ids=('equilibrium',))
        self.ACTIONS = (
            QVizPluginAction(
                0,
                'Overlay J_tor on the equilibrium (flux, time)...',
                run=self._drawJtor,
                description=('The toroidal current density of the '
                             'equilibrium, each flux surface coloured by '
                             'j_tor at that level, beside j_tor over the '
                             'normalised flux and the case\'s clock.')),
            QVizPluginAction(
                1,
                'Overlay T_e on the equilibrium (flux, time)...',
                run=self._drawTe,
                description=('The electron temperature, over the '
                             'equilibrium\'s flux surfaces and over the '
                             'normalised flux and the case\'s clock, where '
                             'the case holds it per slice.')),
            QVizPluginAction(
                2,
                'Overlay n_e on the equilibrium (flux, time)...',
                run=self._drawNe,
                description=('The electron density, over the equilibrium\'s '
                             'flux surfaces and over the normalised flux and '
                             'the case\'s clock, where the case holds it per '
                             'slice.')),
        )

    # --------------------------------------------------------------- the line

    def _drawJtor(self, context):
        return self._draw(context, 'j_tor', entry=0)

    def _drawTe(self, context):
        return self._draw(context, 'te', entry=1)

    def _drawNe(self, context):
        return self._draw(context, 'ne', entry=2)

    def _draw(self, context, quantity, entry):
        """One line: the quantity over the equilibrium and over time.

        The window the entry draws is the one `McpGuiCore` opens for that
        quantity, and a quantity the case holds no value for is the named
        refusal the read answers back -- the same refusal a menu line would say
        in the log of the case, carried here to whoever asked.
        """
        view = context.view
        uri = view.dataSource.uri
        occurrence = 0
        answers = context.answers
        if answers is not None and answers.occurrence != 0:
            raise ValueError(
                'equilibriumprofile reads occurrence 0 of the equilibrium IDS, '
                'so it cannot be opened on occurrence %d as "%s" asks.'
                % (answers.occurrence, answers.figureKey))
        from imasviz.VizAgent.core import McpGuiCore
        figureKey = None if answers is None else answers.figureKey
        reuse = bool(answers is not None and answers.reuse)
        result = McpGuiCore(api=context.api).equilibrium_profile_heatmap(
            uri, quantity, occurrence=occurrence, figure_key=figureKey,
            reuse=reuse)
        return self._register(context, result['figure'], uri, occurrence, entry)

    def _register(self, context, key, uri, occurrence, entry):
        """Register the drawn figure under its case and stamp it for a session.

        The stamp carries the entry, which is the quantity: a session puts the
        window back under the quantity it saved, and `time` is the one no line
        asks -- the reference slice is the case's own last, which a replay
        answers the same way rather than re-asking.
        """
        api = context.api
        frame = api.figureframes[key]
        api.AddNodeToFigure(key, context.view.dataSource.dataKey2(key), (uri, None))
        frame.pluginWindow = QVizPluginWindow(
            uri=uri, plugin=self.PLUGIN_NAME, entry=entry, ids=self.IDS,
            occurrence=occurrence, time=None)
        return frame

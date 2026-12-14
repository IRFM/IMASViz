# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The one ask about the jobs of a session: the state of one, as it stands.

A call that outlives the wait a surface gives it lands in the `jobs`
registry instead of nowhere (`VizAgent/jobs.py`), and the record that
registry keeps is what this mixin reads back. The gesture is a read --
it moves no job and draws nothing -- which is why the loop keeps it
among the reads that ground a claim (`agent_guards._READ_GESTURES`):
a completed job carries the answer its gesture wrote, and that answer
is what a claim of work on a figure stands on.

The figure keys are lifted to the top of the answer for exactly that
reason: `_groundedFigureKeys` reads `figure` / `window` / `figures` /
`drawn` at the TOP level of a result, and a record nests the gesture's
answer under `result`. A completed job whose draw went onto
`CouplingImage:1` would otherwise ground nothing, and the honest
« la figure de couplage est tracée » after the job finished would meet
the unperformed-work guard the way an honest report once did.
"""


class JobOps:
    """The jobs of the session, and the one ask they answer."""

    def job_status(self, job_id):
        """The record of one job, as it stands, and the figure it drew.

        The record is the registry's own -- `job_id`, `tool_name`,
        `status` (`running`, `completed` or `error`), `progress`,
        `message`, `partial_data`, the gesture's `result` or the `error`
        that closed it, the `params` the call was asked with, and the two
        dates. A completed job lifts the fields the loop grounds a figure
        on -- `figure`, `window`, `figures`, `drawn` -- to the top of the
        answer, the way the gesture that wrote them answers them; a job
        still running or closed as `error` carries nothing to lift. An
        unknown `job_id` is refused by the registry, by name.
        """
        record = self.jobs.get(job_id)
        answer = dict(record)
        result = record['result']
        if isinstance(result, dict):
            for field in ('figure', 'window'):
                value = result.get(field)
                if isinstance(value, str) and value:
                    answer[field] = value
            for field in ('figures', 'drawn'):
                value = result.get(field)
                if isinstance(value, (list, tuple)):
                    answer[field] = value
        return answer
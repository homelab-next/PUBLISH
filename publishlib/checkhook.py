"""The independent checker's hook: every real write is checked before it is kept (family ruling 9).

`check_before_write(folder_view)` is called once by every writing command that really writes, with the data folder as it WOULD be
after the write, before anything is written: `folder_view` maps each file's path inside the data folder
(`templates/tpl.update@1.json`, `products/PRD-0001.json`, `decisions/DEC-0001.json`) to the text of that file, the files about to
be written included. It returns the HARD problems the checker finds, one line each; [] means nothing to say. `write.guard` keeps
only the problems the folder did not already have, so a damaged folder can still be added to; a new problem refuses the write
(exit 1, the reasons shown, nothing written).

The independent checker is written by another author from the design alone and is wired in here; until then nothing is said.
"""


def check_before_write(folder_view):
    return []

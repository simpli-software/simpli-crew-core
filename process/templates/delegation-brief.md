GOAL: <one sentence>
DONE WHEN: <the observable result to return>
CONTEXT: <paths, issue numbers, decisions already made, what is ruled out>
SCOPE: <files or areas it may touch; what is out>
DON'T: <no merges, deploys, sending or paid calls; at most N sources; no spawning agents>
RETURN: <shape of the answer: verdict + file:line, failures only, a path>

Report in at most 15 lines: verdict, findings with file:line, test counts, head commit. Put the
full write-up in the PR body or a file, not the report. End with a "Lessons:" block only if
something new broke.

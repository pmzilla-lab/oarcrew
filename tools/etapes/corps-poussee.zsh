# Corps d'une poussée de l'auteur : il remplace la ligne « sortir 0 » sous « CORPS DU FICHIER » d'une copie de modele-geste.zsh.
# La session remplit les quatre valeurs vides, écrites telles quelles (sans variable ni commentaire sur la ligne). Sans elles, l'essai à blanc est rouge.
# REPO : dossier principal du projet, chemin absolu. BR : branche poussée. TIP : le commit relu, en 40 caractères ; lui seul est poussé, et
# la simulation contrôle la revue sur BR et TIP.
# TICKET: key of the ticket of this push. The push closes no ticket: the green pass does.
REPO=""
BR=""
TIP=""
TICKET=""
# 1 when a gesture of the user is left after the push: the ticket then waits for it.
GESTURE_LEFT=0
# With GESTURE_LEFT=1: absolute path of a file that holds the text of that gesture, shown on the ticket. Empty: a general text.
GESTURE_FILE=""
[[ -n "$REPO" && -n "$BR" && -n "$TIP" && -n "$TICKET" ]] || { print -r -- "folder, branch, commit or ticket missing: nothing is run"; sortir 2; }
# La destination est celle du réglage after_push.main_ref ; un réglage qui ne nomme pas une branche d'un distant ne pousse rien.
# The commit of main before the push: with TIP, the two ends of what is pushed. "faire" prints its command first; the commit is the last 40 characters.
FROM="$(faire python3 -I "$REPO/tools/after_push.py" main-commit)"
faire python3 -I "$REPO/tools/after_push.py" push --branch "$BR" --tip "$TIP" || sortir 1
# Poussée réussie : ce qui suit ne change plus le code du geste, interruption comprise. L'arrêt du masquage (code 7) reste.
print -r -- "push succeeded: ${BR} is pushed; the end remains (tickets, worktree, suites)"
faire trap 'print -r -- "warning: end of push interrupted"; code=0; exit 0' INT TERM HUP
faire trap 'code=0; exit 0' PIPE
extra=(); [[ "$GESTURE_LEFT" == 1 ]] && extra=(--gesture-left)
[[ "$GESTURE_LEFT" == 1 && -n "$GESTURE_FILE" ]] && extra+=(--gesture-file "$GESTURE_FILE")
faire python3 -I "$REPO/tools/after_push.py" done --branch "$BR" --ticket "$TICKET" --from="${FROM[-40,-1]}" --to "$TIP" "${extra[@]}" || print -r -- "warning: end of push not done"
sortir 0

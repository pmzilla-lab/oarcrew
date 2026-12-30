# Corps d'une poussée de l'auteur : il remplace la ligne « sortir 0 » sous « CORPS DU FICHIER » d'une copie de modele-geste.zsh.
# La session remplit les quatre valeurs vides, écrites telles quelles (sans variable ni commentaire sur la ligne). Sans elles, l'essai à blanc est rouge.
# REPO : dossier principal du projet, chemin absolu. BR : branche poussée. TIP : le commit relu, en 40 caractères ; lui seul est poussé, et
# la simulation contrôle la revue sur BR et TIP. TICKET : clé du ticket que cette poussée termine.
REPO=""
BR=""
TIP=""
TICKET=""
# 1 s'il reste un geste après la poussée : le ticket passe en attente au lieu d'être fermé.
GESTURE_LEFT=0
[[ -n "$REPO" && -n "$BR" && -n "$TIP" && -n "$TICKET" ]] || { print -r -- "folder, branch, commit or ticket missing: nothing is run"; sortir 2; }
# La destination est celle du réglage after_push.main_ref ; un réglage qui ne nomme pas une branche d'un distant ne pousse rien.
faire python3 -I "$REPO/tools/after_push.py" push --branch "$BR" --tip "$TIP" || sortir 1
# Poussée réussie : ce qui suit ne change plus le code du geste, interruption comprise. L'arrêt du masquage (code 7) reste.
print -r -- "push succeeded: ${BR} is pushed; the end remains (worktree and ticket)"
faire trap 'print -r -- "warning: end of push interrupted"; code=0; exit 0' INT TERM HUP
faire trap 'code=0; exit 0' PIPE
extra=(); [[ "$GESTURE_LEFT" == 1 ]] && extra=(--gesture-left)
faire python3 -I "$REPO/tools/after_push.py" done --branch "$BR" --ticket "$TICKET" "${extra[@]}" || print -r -- "warning: end of push not done"
sortir 0

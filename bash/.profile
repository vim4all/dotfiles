# ~/.profile: executed for login shells, including the graphical session
# (which runs it with sh, not bash). Not read by bash if ~/.bash_profile or
# ~/.bash_login exists.
#
# PATH and the shared environment live in ~/.config/shell/env.sh, which
# ~/.bashrc also sources, so the session, terminals and `ssh host cmd` agree.

#umask 022

[ -r "$HOME/.config/shell/env.sh" ] && . "$HOME/.config/shell/env.sh"

if [ -n "$BASH_VERSION" ] && [ -f "$HOME/.bashrc" ]; then
    . "$HOME/.bashrc"
fi

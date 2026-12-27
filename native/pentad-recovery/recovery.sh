# Offer the menu only after console login on the rescue entry.
if [ "$(tty 2>/dev/null)" = /dev/tty1 ] && grep -qw 'pentad.recovery=1' /proc/cmdline; then
    sudo /usr/bin/pentad-recovery menu
fi

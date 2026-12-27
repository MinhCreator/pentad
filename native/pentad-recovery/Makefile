install:
	install -Dm755 recovery.py $(DESTDIR)/usr/bin/pentad-recovery
	install -Dm644 -t $(DESTDIR)/usr/share/libalpm/hooks *.hook
	install -Dm644 -t $(DESTDIR)/usr/lib/systemd/system pentad-recovery.service pentad-recovery.timer
	install -Dm644 recovery.sh $(DESTDIR)/etc/profile.d/pentad-recovery.sh
	install -Dm755 42_pentad $(DESTDIR)/etc/grub.d/42_pentad

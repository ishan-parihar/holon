--- lines 4391-4416 ---
    def _tick_locked(self, foreground: bool = False) -> dict:
        # The body, under the lock. `_tick_locked` exists so `tick` reads as one policy (lock,
        # run, release) and the heartbeat's work stays a plain method the tests call directly.
        salvaged = self._salvage()
        # The adopted estate, observed on the same heartbeat that observes everything else. It had no
        # automatic caller at all — `reconcile` was a manual command — so every adopted row went stale
        # an hour after anyone last ran it and the doctor's `automation.unseen` fired on every tick.
        # Best-effort by contract: a probe that cannot run must not take the heartbeat with it.
        try:
            from holon.execution import automations
            automations.reconcile_if_due(self)
        except Exception:
            pass
        # THE QUALITY DOSSIER, ON THE SAME HEARTBEAT -- the third mechanism this session found with
        # no automatic caller. `dossier.build` is tested, `Lifecycle.set_dossier` is written, and the
        # only caller was `holon lifecycle dossier`, once per automation, by hand. Measured live
        # 2026-11-23: **0 of 125 automations had one.** Objective 2's whole point is that the
        # load-bearing parts of a dossier are what the automation actually WROTE, measured rather
        # than declared -- and a dossier nobody generates measures nothing.
        #
        # Bounded: a few per tick, so a 125-row estate is covered over minutes rather than in one
        # long stall, and `last_tick`'s liveness stamp is never the thing that pays for it.
        try:
            # `refresh_probed=True`: the sweep visits attached-but-UNPROVED rows as well, so a
            # dossier that could not be proved when it was attached is re-read once the automation's
            # own runs have supplied the evidence. Measured live 2026-11-23: 125 dossiers, 0 proved,
--- lines 4665-4678 ---
                self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "run-script", sid])
                spawned += 1
                fired.append({"script": sid, "spawned": True})
        # The heartbeat's liveness stamp: the last successful tick's unix seconds, at
        # .clock/last_tick — the file the gateway's clock organ and the kernel's own
        # timer both write, and the doctor's heartbeat.stale check reads. Best-effort by
        # contract (organs.rs): a tick that cannot write it still did its work.
        try:
            clock_dir = self.home.root / ".clock"
            clock_dir.mkdir(exist_ok=True)
            (clock_dir / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
        except OSError:
            pass
        return {"swept": swept, "orphaned": len(orphaned), "triggered": triggered, "fired": fired, "notified": notified, "delivered": delivered,

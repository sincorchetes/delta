- **A backup no longer ends with a warning about Borg's own files.** With your whole home folder as the source, Borg copied
  `~/.config/borg/security`, which it rewrites while it works, and said «file changed while we backed it up»: the window told
  «Backup completed with warnings» with a path nobody could act on. That folder is now skipped, like the cache.

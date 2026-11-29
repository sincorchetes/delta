- **The window tells the state of the passphrase of now, not the one of a read before.** The daemon looked in the keyring after
  answering, so a window opened after a while still said that your files were protected, and the missing passphrase showed at the
  next refresh. Now a read that finds its knowledge stale waits up to a quarter of a second for the keyring.

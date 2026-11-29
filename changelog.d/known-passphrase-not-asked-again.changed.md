- **Choosing a folder that already holds your backups no longer asks for the passphrase if the keyring has it.** The wizard
  tries the passphrase that the keyring keeps for that folder first, and only asks for it when there is none (or it is not
  the one that opens the repository). To the daemon, `UseRepository` with an empty passphrase now means "the one in the
  keyring".

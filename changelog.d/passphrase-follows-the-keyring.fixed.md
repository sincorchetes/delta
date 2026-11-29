- **The window follows the keyring.** If the passphrase of the backups is deleted from the keyring, the window now says so and
  asks for it (before, it went on saying that your files were protected until the next backup failed), and it goes back to
  normal as soon as the passphrase is there again. The daemon looks in the keyring in the background, so a locked keyring
  never holds it up.

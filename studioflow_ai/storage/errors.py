"""Fixed-message persistence errors; never include SQL, payloads, or paths."""


class StorageError(Exception):
    message = "Workspace storage operation failed."

    def __init__(self) -> None:
        super().__init__(self.message)


class StorageInputError(StorageError):
    message = "Workspace input is invalid."


class StorageNotFoundError(StorageError):
    message = "The requested workspace record does not exist."


class StorageConflictError(StorageError):
    message = "An existing workspace record conflicts with the supplied content."


class StorageDataError(StorageError):
    message = "Stored workspace data failed validation."


class StorageVersionError(StorageError):
    message = "Workspace database schema is unsupported; no migration was performed."


class StorageConfigurationError(StorageError):
    message = "Persistent workflow provider or budget configuration is inconsistent."


class ArtifactExportError(StorageError):
    message = "Artifact export failed or conflicts with an existing export."

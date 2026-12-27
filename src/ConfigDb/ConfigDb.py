import json
from pathlib import Path
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Union


Callback = Callable[[str, Any], None]
ConfigPath = Union[str, Path]


class ConfigDb:
    _instance: Optional["ConfigDb"] = None
    _instance_lock = Lock()

    def __new__(cls, filepath: str | Path | None = None) -> "ConfigDb":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
            return cls._instance

    def __init__(self, filepath: str | Path | None = None) -> None:
        with self._instance_lock:
            if getattr(self, "_initialized", False):
                return

            self.values: Dict[str, Any] = {}
            self.callbacks: Dict[str, List[Callback]] = {}
            if filepath is not None:
                self.file_path = Path(filepath)
            else:
                self.file_path: Optional[Path] = Path.home() / "config.json"
            self._lock = Lock()
            self._initialized = True

    @staticmethod
    def get_instance() -> "ConfigDb":
        return ConfigDb()

    # add a new key with a value, and an empty callback list
    def create_value(self, key: str, value: Any) -> None:
        with self._lock:
            # if it exists then we update it, otherwise we create it with an empty callback list
            if  key in self.values:
                self.update_value(key, value)
            else:
                self.values[key] = value
                self.callbacks.setdefault(key, [])

    # check if a key exists in the configuration
    def key_exists(self, key: str) -> bool:
        with self._lock:
            return key in self.values   

    # remove a key and any callbacks
    def remove_key(self, key: str) -> None:
        with self._lock:
            if key not in self.values:
                raise KeyError(f"Configuration key does not exist: {key}")
            self.values.pop(key)
            self.callbacks.pop(key, None)

    # if you update a key both the value will be set and any registered callback will be called
    # if the key does not exist we create it plus an empty callback list 
    def update_value(self, key: str, value: Any) -> None:
        with self._lock:
            self.values[key] = value
            if key not in self.callbacks:
                self.callbacks[key] = []

            # process all registered callbacks 
            callbacks = tuple(self.callbacks.get(key, ()))
            for callback in callbacks:
                callback(key, value)

    # if you add a callback to an empty key the key will be created with a None value
    # when that value gets updated later the callback will be called with the new value
    def register_callback(self, key: str, callback: Callback) -> None:
        if not callable(callback):
            raise TypeError("callback must be callable")

        # if value does not exist, create it empty to notify when updated
        with self._lock:
            if key not in self.values:  
                self.values[key] = None
            # set the callback for this key
            self.callbacks.setdefault(key, []).append(callback)

    def load_from_json(self, path: ConfigPath) -> None:
        config_path = Path(path)
        if not config_path.is_file():
            raise TypeError("Config File does not exist: " + str(config_path))
        
        with config_path.open("r", encoding="utf-8") as config_file:
            loaded_values = json.load(config_file)

        if not isinstance(loaded_values, dict):
            raise ValueError("The JSON configuration file must contain an object")

        with self._lock:
            for key in self.callbacks:
                loaded_values.setdefault(key, None)
            self.values.clear()
            self.values.update(loaded_values)
            for key in self.values:
                self.callbacks.setdefault(key, [])
            self.file_path = config_path

    def save_to_json(self, path: Optional[ConfigPath] = None) -> None:
        with self._lock:
            config_path = Path(path) if path is not None else self.file_path
            if config_path is None:
                raise ValueError("No config file path has been set")
            values = self.values.copy()

        with config_path.open("w", encoding="utf-8") as config_file:
            json.dump(values, config_file, indent=2)
            config_file.write("\n")

        with self._lock:
            self.file_path = config_path

    def set_config_file_path(self, path: ConfigPath) -> None:
        with self._lock:
            self.file_path = Path(path)     

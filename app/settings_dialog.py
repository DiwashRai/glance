import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk
from typing import cast

from app.provider_config import (
    ENABLED_KEY,
    KIND_KEY,
    add_provider,
    format_setting_value,
    format_toml_value,
    get_entries,
    get_providers,
    is_provider_enabled,
    load_raw_config,
    parse_setting_value,
    parse_toml_value,
    remove_provider,
    save_raw_config,
)
from app.types import TomlValue

ConfigValidator = Callable[[dict[str, object]], object]
SECRET_KEY_PARTS = ("token", "password", "secret")
THRESHOLD_KEYS = ("low", "medium", "high")
PAD = 4


@dataclass(slots=True)
class SettingRow:
    key: str
    previous: TomlValue
    var: tk.StringVar


@dataclass(slots=True)
class EntryForm:
    entry: dict[str, TomlValue]
    label: tk.StringVar
    icon: tk.StringVar
    thresholds: dict[str, tk.StringVar]
    requests: tk.StringVar


class ProviderSettingsDialog:
    """Edits [providers.*] and their [[entries]] in the config file the updater reads."""

    def __init__(
        self,
        master: tk.Misc,
        config_path: Path,
        provider_kinds: Sequence[str],
        validate: ConfigValidator,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        self.config_path = config_path
        self.provider_kinds = list(provider_kinds)
        self.validate = validate
        self.on_close = on_close
        self.data = load_raw_config(config_path)
        self.selected: str | None = None
        self.names: list[str] = []
        self.enabled_var = tk.BooleanVar(value=True)
        self.setting_rows: list[SettingRow] = []
        self.entry_forms: list[EntryForm] = []

        self.root = tk.Toplevel(master)
        self.root.title(f"Glance providers: {config_path}")
        self.root.attributes("-topmost", True)  # pyright: ignore [reportUnknownMemberType]
        self.root.geometry("900x560")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.build_layout()
        self.refresh_provider_list()
        if self.names:
            self.select(self.names[0])

    # ---- Layout --------------------------------------------------------------------------

    def build_layout(self) -> None:
        sidebar = tk.Frame(self.root, padx=PAD, pady=PAD)
        sidebar.pack(side="left", fill="y")
        self.listbox = tk.Listbox(sidebar, exportselection=False, width=28)
        self.listbox.pack(fill="y", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_list_select)

        add_row = tk.Frame(sidebar)
        add_row.pack(fill="x", pady=(PAD, 0))
        self.new_name_var = tk.StringVar()
        default_kind = self.provider_kinds[0] if self.provider_kinds else ""
        self.new_kind_var = tk.StringVar(value=default_kind)
        tk.Label(add_row, text="Name").grid(row=0, column=0, sticky="w")
        tk.Entry(add_row, textvariable=self.new_name_var, width=16).grid(row=0, column=1)
        tk.Label(add_row, text="Kind").grid(row=1, column=0, sticky="w")
        ttk.Combobox(
            add_row,
            textvariable=self.new_kind_var,
            values=self.provider_kinds,
            state="readonly",
            width=14,
        ).grid(row=1, column=1)
        tk.Button(sidebar, text="Add provider", command=self.add_provider).pack(fill="x")
        tk.Button(sidebar, text="Remove provider", command=self.remove_provider).pack(fill="x")

        buttons = tk.Frame(self.root, padx=PAD, pady=PAD)
        buttons.pack(side="bottom", fill="x")
        tk.Button(buttons, text="Cancel", command=self.close).pack(side="right")
        tk.Button(buttons, text="Save", command=self.save).pack(side="right", padx=PAD)

        container = tk.Frame(self.root)
        container.pack(side="left", fill="both", expand=True)
        canvas = tk.Canvas(container, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas.yview)  # pyright: ignore [reportUnknownMemberType, reportUnknownArgumentType]
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.form = tk.Frame(canvas, padx=PAD, pady=PAD)
        canvas.create_window((0, 0), window=self.form, anchor="nw")
        self.form.bind(
            "<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all"))
        )

    def refresh_provider_list(self) -> None:
        providers = get_providers(self.data)
        self.names = list(providers)
        self.listbox.delete(0, "end")
        for name in self.names:
            provider = providers[name]
            state = "" if is_provider_enabled(provider) else "  (disabled)"
            self.listbox.insert("end", f"{name} [{provider.get(KIND_KEY, '?')}]{state}")
        if self.selected in self.names:
            index = self.names.index(self.selected)
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(index)

    def render_form(self) -> None:
        for widget in self.form.winfo_children():
            widget.destroy()
        self.setting_rows = []
        self.entry_forms = []
        if self.selected is None:
            tk.Label(self.form, text="Add a provider to get started.").pack(anchor="w")
            return

        provider = get_providers(self.data)[self.selected]
        header = tk.Frame(self.form)
        header.pack(fill="x")
        title = f"{self.selected} ({provider.get(KIND_KEY, '?')})"
        tk.Label(header, text=title, font=("TkDefaultFont", 12, "bold")).pack(side="left")
        self.enabled_var.set(is_provider_enabled(provider))
        tk.Checkbutton(header, text="Enabled", variable=self.enabled_var).pack(side="left", padx=12)

        self.render_settings(provider)
        self.render_entries()

    def render_settings(self, provider: dict[str, TomlValue]) -> None:
        box = tk.LabelFrame(self.form, text="Settings", padx=PAD, pady=PAD)
        box.pack(fill="x", pady=PAD)
        row = 0
        for key, value in provider.items():
            if key in (KIND_KEY, ENABLED_KEY):
                continue
            var = tk.StringVar(value=format_setting_value(value))
            self.setting_rows.append(SettingRow(key=key, previous=value, var=var))
            tk.Label(box, text=key).grid(row=row, column=0, sticky="w")
            show = "*" if any(part in key.lower() for part in SECRET_KEY_PARTS) else ""
            value_entry = tk.Entry(box, textvariable=var, width=60, show=show)
            value_entry.grid(row=row, column=1, sticky="we")
            tk.Button(box, text="Remove", command=lambda k=key: self.remove_setting(k)).grid(
                row=row, column=2, padx=PAD
            )
            row += 1

        self.new_key_var = tk.StringVar()
        self.new_value_var = tk.StringVar()
        key_entry = tk.Entry(box, textvariable=self.new_key_var, width=20)
        key_entry.grid(row=row, column=0, sticky="w")
        value_entry = tk.Entry(box, textvariable=self.new_value_var, width=60)
        value_entry.grid(row=row, column=1, sticky="we")
        tk.Button(box, text="Add setting", command=self.add_setting).grid(
            row=row, column=2, padx=PAD
        )

    def render_entries(self) -> None:
        box = tk.LabelFrame(self.form, text="Counts", padx=PAD, pady=PAD)
        box.pack(fill="x", pady=PAD)
        for entry in get_entries(self.data):
            if entry.get("provider") == self.selected:
                self.render_entry(box, entry)
        tk.Button(box, text="Add count", command=self.add_entry).pack(anchor="w", pady=PAD)

    def render_entry(self, parent: tk.Misc, entry: dict[str, TomlValue]) -> None:
        raw_thresholds = entry.get("thresholds", {})
        thresholds = (
            cast(dict[str, TomlValue], raw_thresholds) if isinstance(raw_thresholds, dict) else {}
        )
        form = EntryForm(
            entry=entry,
            label=tk.StringVar(value=str(entry.get("label", ""))),
            icon=tk.StringVar(value=str(entry.get("icon", ""))),
            thresholds={
                key: tk.StringVar(value=format_setting_value(thresholds.get(key, 0)))
                for key in THRESHOLD_KEYS
            },
            requests=tk.StringVar(value=format_toml_value(entry.get("requests", []))),
        )
        self.entry_forms.append(form)

        frame = tk.Frame(parent, bd=1, relief="groove", padx=PAD, pady=PAD)
        frame.pack(fill="x", pady=(0, PAD))
        tk.Label(frame, text="Label").grid(row=0, column=0, sticky="w")
        tk.Entry(frame, textvariable=form.label, width=24).grid(row=0, column=1, sticky="w")
        tk.Label(frame, text="Icon").grid(row=0, column=2, sticky="w")
        tk.Entry(frame, textvariable=form.icon, width=6).grid(row=0, column=3, sticky="w")
        tk.Button(frame, text="Remove", command=lambda: self.remove_entry(entry)).grid(
            row=0, column=7, padx=PAD
        )
        tk.Label(frame, text="Thresholds").grid(row=1, column=0, sticky="w")
        for column, key in enumerate(THRESHOLD_KEYS, start=1):
            cell = tk.Frame(frame)
            cell.grid(row=1, column=column, sticky="w")
            tk.Label(cell, text=key).pack(side="left")
            tk.Entry(cell, textvariable=form.thresholds[key], width=5).pack(side="left")
        tk.Label(frame, text="Requests").grid(row=2, column=0, sticky="w")
        tk.Entry(frame, textvariable=form.requests, width=80).grid(
            row=2, column=1, columnspan=7, sticky="we"
        )

    # ---- Form <-> Data -------------------------------------------------------------------

    def commit_form(self) -> None:
        """Writes the visible form back into self.data. Raises ValueError on bad input."""
        if self.selected is None:
            return

        provider = get_providers(self.data)[self.selected]
        for row in self.setting_rows:
            try:
                provider[row.key] = parse_setting_value(row.var.get(), row.previous)
            except ValueError as exc:
                raise ValueError(f"{self.selected}.{row.key}: {exc}") from exc
        provider[ENABLED_KEY] = bool(self.enabled_var.get())

        for form in self.entry_forms:
            label = form.label.get().strip()
            if not label:
                raise ValueError(f"{self.selected}: every count needs a label")
            thresholds: dict[str, TomlValue] = {}
            for key, var in form.thresholds.items():
                try:
                    thresholds[key] = int(var.get())
                except ValueError as exc:
                    raise ValueError(f"{label}: threshold '{key}' must be a whole number") from exc
            requests = parse_toml_value(form.requests.get())
            if not isinstance(requests, list) or not all(isinstance(r, dict) for r in requests):
                raise ValueError(f"{label}: requests must be a list of tables, e.g. [{{ a = 1 }}]")
            form.entry["label"] = label
            form.entry["icon"] = form.icon.get()
            form.entry["thresholds"] = thresholds
            form.entry["requests"] = requests

    def try_commit(self) -> bool:
        try:
            self.commit_form()
        except ValueError as exc:
            messagebox.showerror("Invalid setting", str(exc), parent=self.root)
            return False
        return True

    def select(self, name: str | None) -> None:
        self.selected = name
        self.refresh_provider_list()
        self.render_form()

    # ---- Actions -------------------------------------------------------------------------

    def on_list_select(self, _event: object) -> None:
        selection = cast(tuple[int, ...], self.listbox.curselection())  # pyright: ignore [reportUnknownMemberType]
        if not selection or self.names[selection[0]] == self.selected:
            return
        if not self.try_commit():
            self.refresh_provider_list()
            return
        self.select(self.names[selection[0]])

    def add_provider(self) -> None:
        if not self.try_commit():
            return
        name = self.new_name_var.get().strip()
        try:
            add_provider(self.data, name, self.new_kind_var.get())
        except ValueError as exc:
            messagebox.showerror("Cannot add provider", str(exc), parent=self.root)
            return
        self.new_name_var.set("")
        self.select(name)

    def remove_provider(self) -> None:
        if self.selected is None:
            return
        prompt = f"Remove provider '{self.selected}' and its counts?"
        if not messagebox.askyesno("Remove provider", prompt, parent=self.root):
            return
        remove_provider(self.data, self.selected)
        names = list(get_providers(self.data))
        self.select(names[0] if names else None)

    def add_setting(self) -> None:
        if self.selected is None or not self.try_commit():
            return
        key = self.new_key_var.get().strip()
        if not key or key in (KIND_KEY, ENABLED_KEY):
            messagebox.showerror("Cannot add setting", "Enter a setting name", parent=self.root)
            return
        provider = get_providers(self.data)[self.selected]
        provider[key] = parse_setting_value(self.new_value_var.get(), provider.get(key))
        self.render_form()

    def remove_setting(self, key: str) -> None:
        if self.selected is None or not self.try_commit():
            return
        get_providers(self.data)[self.selected].pop(key, None)
        self.render_form()

    def add_entry(self) -> None:
        if self.selected is None or not self.try_commit():
            return
        get_entries(self.data).append(
            {
                "provider": self.selected,
                "label": self.selected,
                "icon": "",
                "thresholds": {"low": 1, "medium": 5, "high": 10},
                "requests": [],
            }
        )
        self.render_form()

    def remove_entry(self, entry: dict[str, TomlValue]) -> None:
        if not self.try_commit():
            return
        entries = get_entries(self.data)
        entries[:] = [item for item in entries if item is not entry]
        self.render_form()

    def save(self) -> None:
        if not self.try_commit():
            return
        try:
            self.validate(cast(dict[str, object], self.data))
            save_raw_config(self.config_path, self.data)
        except (OSError, TypeError, ValueError) as exc:
            messagebox.showerror("Cannot save", str(exc), parent=self.root)
            return
        self.close()

    def close(self) -> None:
        self.root.destroy()
        if self.on_close is not None:
            self.on_close()

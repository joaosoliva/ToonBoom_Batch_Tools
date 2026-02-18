from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import subprocess
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.tool_base import ToolContext


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace(":", r"\:")
        .replace("'", r"\'")
        .replace("%", r"\%")
    )


@dataclass
class MovJoinOverlayTool:
    ctx: ToolContext
    name = "MOV Join + Overlay"

    def build_ui(self, parent: tk.Frame) -> None:
        self.parent = parent
        self.files: list[Path] = []
        self.output_var = tk.StringVar(value="")

        row = 0

        ttk.Label(parent, text="Arquivos .mov selecionados (ordem de concatenação):").grid(
            row=row, column=0, sticky="w", padx=8, pady=6
        )
        row += 1

        self.file_list = tk.Listbox(parent, height=10)
        self.file_list.grid(row=row, column=0, columnspan=4, sticky="nsew", padx=8, pady=4)
        row += 1

        ttk.Button(parent, text="Adicionar .mov", command=self._pick_files).grid(
            row=row, column=0, sticky="w", padx=8, pady=4
        )
        ttk.Button(parent, text="Remover selecionado", command=self._remove_selected).grid(
            row=row, column=1, sticky="w", padx=8, pady=4
        )
        ttk.Button(parent, text="Mover para cima", command=lambda: self._move_selected(-1)).grid(
            row=row, column=2, sticky="w", padx=8, pady=4
        )
        ttk.Button(parent, text="Mover para baixo", command=lambda: self._move_selected(1)).grid(
            row=row, column=3, sticky="w", padx=8, pady=4
        )
        row += 1

        ttk.Label(parent, text="Output .mp4:").grid(row=row, column=0, sticky="w", padx=8, pady=6)
        ttk.Entry(parent, textvariable=self.output_var, width=70).grid(
            row=row, column=1, columnspan=2, sticky="we", padx=8
        )
        ttk.Button(parent, text="Salvar como", command=self._pick_output).grid(
            row=row, column=3, sticky="w", padx=8
        )
        row += 1

        ttk.Button(parent, text="Gerar MP4 final", command=self.run).grid(
            row=row, column=3, sticky="e", padx=8, pady=8
        )
        row += 1

        ttk.Label(parent, text="Console / Debug:").grid(row=row, column=0, sticky="w", padx=8, pady=6)
        row += 1

        self.console = tk.Text(parent, height=12, bg="#111111", fg="#00ff00", insertbackground="white")
        self.console.grid(row=row, column=0, columnspan=4, sticky="nsew", padx=8, pady=6)

        parent.grid_columnconfigure(1, weight=1)
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_rowconfigure(row, weight=1)

    def log(self, msg: str) -> None:
        self.console.insert("end", msg + "\n")
        self.console.see("end")
        self.console.update_idletasks()

    def _refresh_list(self) -> None:
        self.file_list.delete(0, "end")
        for path in self.files:
            self.file_list.insert("end", str(path))

    def _pick_files(self) -> None:
        paths = filedialog.askopenfilenames(filetypes=[("MOV files", "*.mov")])
        if not paths:
            return

        for item in paths:
            path = Path(item)
            if path not in self.files:
                self.files.append(path)

        self._refresh_list()

    def _remove_selected(self) -> None:
        sel = self.file_list.curselection()
        if not sel:
            return

        idx = sel[0]
        self.files.pop(idx)
        self._refresh_list()

    def _move_selected(self, direction: int) -> None:
        sel = self.file_list.curselection()
        if not sel:
            return

        idx = sel[0]
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.files):
            return

        self.files[idx], self.files[new_idx] = self.files[new_idx], self.files[idx]
        self._refresh_list()
        self.file_list.selection_set(new_idx)

    def _pick_output(self) -> None:
        p = filedialog.asksaveasfilename(
            defaultextension=".mp4",
            filetypes=[("MP4 files", "*.mp4")],
            title="Salvar vídeo final como",
        )
        if p:
            self.output_var.set(p)

    def run(self) -> None:
        self.console.delete("1.0", "end")

        try:
            if not self.files:
                raise ValueError("Selecione pelo menos 1 arquivo .mov.")

            missing = [str(path) for path in self.files if not path.exists()]
            if missing:
                raise FileNotFoundError("Arquivos não encontrados:\n" + "\n".join(missing))

            output_path = Path(self.output_var.get()).resolve()
            if not output_path.name:
                raise ValueError("Defina o arquivo de saída .mp4.")
            if output_path.suffix.lower() != ".mp4":
                output_path = output_path.with_suffix(".mp4")

            output_path.parent.mkdir(parents=True, exist_ok=True)

            ffmpeg = self.ctx.config.get("ffmpeg_path", "ffmpeg")

            self.log("=== MOV JOIN + OVERLAY ===")
            self.log(f"FFmpeg: {ffmpeg}")
            self.log(f"Output: {output_path}")

            with tempfile.TemporaryDirectory(prefix="tb_mov_join_") as tmp_dir_str:
                tmp_dir = Path(tmp_dir_str)
                encoded_parts: list[Path] = []

                for i, mov_path in enumerate(self.files, start=1):
                    clip_name = mov_path.stem
                    escaped_name = _escape_drawtext(clip_name)
                    part_out = tmp_dir / f"part_{i:04d}.mp4"

                    drawtext = (
                        "drawtext="
                        f"text='{escaped_name}':"
                        "fontcolor=white:borderw=2:bordercolor=black:"
                        "fontsize=42:"
                        "x=w-tw-40:y=30"
                    )

                    cmd_overlay = [
                        ffmpeg,
                        "-hide_banner",
                        "-y",
                        "-i",
                        str(mov_path),
                        "-vf",
                        drawtext,
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a?",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-preset",
                        "medium",
                        "-crf",
                        "18",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-movflags",
                        "+faststart",
                        str(part_out),
                    ]

                    self.log("\n------------------------------")
                    self.log(f"[{i}/{len(self.files)}] Overlay: {mov_path.name}")
                    self.log("CMD: " + " ".join(cmd_overlay))

                    proc_overlay = subprocess.run(cmd_overlay, capture_output=True, text=True)
                    if proc_overlay.stdout:
                        self.log(proc_overlay.stdout)
                    if proc_overlay.stderr:
                        self.log(proc_overlay.stderr)
                    if proc_overlay.returncode != 0:
                        raise RuntimeError(f"Falha ao processar overlay em {mov_path.name}")

                    encoded_parts.append(part_out)

                concat_list = tmp_dir / "concat_list.txt"
                concat_list.write_text(
                    "\n".join(f"file '{part.as_posix()}'" for part in encoded_parts),
                    encoding="utf-8",
                )

                cmd_concat = [
                    ffmpeg,
                    "-hide_banner",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c",
                    "copy",
                    str(output_path),
                ]

                self.log("\n==============================")
                self.log("Concatenando partes...")
                self.log("CMD: " + " ".join(cmd_concat))

                proc_concat = subprocess.run(cmd_concat, capture_output=True, text=True)
                if proc_concat.stdout:
                    self.log(proc_concat.stdout)
                if proc_concat.stderr:
                    self.log(proc_concat.stderr)
                if proc_concat.returncode != 0:
                    raise RuntimeError("Falha ao concatenar os arquivos processados")

            messagebox.showinfo("Sucesso", f"Vídeo final gerado com sucesso:\n{output_path}")

        except Exception as exc:
            self.log("\n❌ ERRO:")
            self.log(str(exc))
            messagebox.showerror("Erro", str(exc))

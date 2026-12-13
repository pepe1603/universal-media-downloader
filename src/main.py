#!/usr/bin/env python3
"""
Universal Media Downloader (UMD)
CLI multiplataforma para descargar contenido multimedia.
"""

import logging
import os
import sys
from pathlib import Path

# Agregar directorio raíz al path para permitir imports absolutos
root_dir = Path(__file__).parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from datetime import datetime
from typing import Optional

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from src.core.batch import (
    MAX_BATCH_ITEMS,
    BatchDownloader,
    BatchFileError,
    looks_like_batch_file,
    parse_batch_file,
)
from src.core.converter import AudioConverter, AudioFormat, recommended_audio_format
from src.core.cookies import Browser, CookieManager
from src.core.covers import SECONDS_BETWEEN_SEARCHES, complete_covers, list_audio_files
from src.core.dependencies import DependencyChecker
from src.core.downloader import MediaDownloader, Quality
from src.core.environment import (
    ANDROID_STORAGE_ROOT,
    EnvironmentDetector,
    EnvironmentInfo,
    EnvironmentType,
)
from src.core.exporter import HistoryExporter
from src.core.file_organizer import DestinationFolder, FileOrganizer
from src.core.metadata import AudioMetadata, MetadataHandler, single_album
from src.core.playlist import (
    MAX_PLAYLIST_ITEMS,
    PlaylistDownloader,
    PlaylistSummary,
    extract_playlist_id,
    has_video_reference,
)
from src.platforms.detector import Platform, PlatformDetector
from src.storage.database import Database
from src.ui.menu import BACK_KEY, ConfirmPrompt, MenuOption, ask_menu, pause, show_header
from src.ui.validation import normalize_url, normalize_user_path, normalize_username

# Forzar UTF-8 en stdout/stderr antes de crear Console()
# Evita UnicodeEncodeError al renderizar el spinner/emoji en consolas Windows legacy (cp1252)
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

console = Console()

# Constantes
APP_NAME = "Universal Media Downloader"
VERSION = "0.4.0"
HOME = "Inicio"
MAX_LISTED_FILES = 20


class UniversalDownloader:
    """Clase principal del Universal Media Downloader."""

    def __init__(self):
        self.console = Console()
        self.env_info: Optional[EnvironmentInfo] = None
        self.base_path: Optional[Path] = None
        self.database = Database()
        self.downloader: Optional[MediaDownloader] = None
        self.playlist_downloader: Optional[PlaylistDownloader] = None
        self.converter = AudioConverter(self.console)
        self.metadata_handler = MetadataHandler(self.console)
        self.exporter = HistoryExporter(self.console)
        self.file_organizer = FileOrganizer(self.console)
        self.cookie_manager: Optional[CookieManager] = None
        self.username = "Usuario"
        self.running = True

    def show_banner(self):
        """Mostrar banner de la aplicación."""
        total_downloads = self.database.get_total_downloads()
        device_name = self.env_info.display_name if self.env_info else "No detectado"

        self.console.print(Panel(
            f"Hola, [bold]{self.username}[/bold] · {device_name} · {total_downloads} descargas",
            title=f"[bold cyan]{APP_NAME}[/bold cyan] [dim]v{VERSION}[/dim]",
            title_align="left",
            box=box.ROUNDED,
            expand=False,
        ))

    def detect_environment(self):
        """Detectar automáticamente el entorno de ejecución."""
        self.console.print("\n[cyan]Detectando entorno...[/cyan]")

        self.env_info = EnvironmentDetector.detect()

        # Mostrar información del entorno
        EnvironmentDetector.show_info(self.env_info, self.console)

        # Si es Termux y no tiene permisos, advertir
        if self.env_info.env_type == EnvironmentType.TERMUX:
            if not self.env_info.has_storage_permission:
                self.console.print("\n[bold yellow]⚠ IMPORTANTE:[/bold yellow]")
                self.console.print("[yellow]Para usar el almacenamiento compartido en Termux:[/yellow]")
                self.console.print("[dim]1. Ejecuta: termux-setup-storage[/dim]")
                self.console.print("[dim]2. Acepta los permisos cuando se soliciten[/dim]")
                self.console.print("[dim]3. Reinicia la aplicación[/dim]")

                if not ConfirmPrompt.ask("\n¿Deseas continuar sin permisos de almacenamiento?", default=True):
                    sys.exit(0)

        # Configurar ruta base
        if self.env_info.is_mobile and self.env_info.has_storage_permission:
            # En móvil, usar carpeta Download como base
            self.base_path = self.env_info.downloads_path
        elif self.env_info.is_mobile:
            # En móvil sin permisos, usar almacenamiento interno (home)
            self.base_path = self.env_info.home_path / "UniversalDownloader"
            self.console.print("\n[yellow]⚠ Sin permisos de almacenamiento compartido.[/yellow]")
            self.console.print("[dim]Los archivos se guardarán en el almacenamiento interno hasta que ejecutes: termux-setup-storage[/dim]")
        else:
            # En desktop, usar UniversalDownloader en home
            self.base_path = self.env_info.downloads_path

        # Crear directorio base
        self.base_path.mkdir(parents=True, exist_ok=True)

        # Inicializar componentes que dependen de base_path
        self.downloader = MediaDownloader(self.base_path, self.console, self.database)
        self.playlist_downloader = PlaylistDownloader(self.downloader, self.console)
        self.batch_downloader = BatchDownloader(self.downloader, self.console)
        self.cookie_manager = CookieManager(self.base_path, self.console, self.database)

        self.console.print(f"\n[green]✓[/green] Entorno configurado: [bold]{self.env_info.display_name}[/bold]")
        self.console.print(f"[dim]Ruta base: {self.base_path}[/dim]")

    def show_main_menu(self) -> str:
        """Muestra el menú principal y devuelve la opción elegida.

        Los números son fijos en todos los dispositivos: "Organizar archivos" (3)
        solo aparece en el móvil, pero no desplaza a las demás opciones.
        """
        options = [
            MenuOption("1", "📥 Descargar", "Video, música, playlist o lista de enlaces (.txt)"),
            MenuOption("2", "📋 Mis descargas", "Ver, buscar, resumen y exportar el historial"),
        ]
        if self.env_info and self.env_info.is_mobile:
            options.append(MenuOption("3", "📁 Organizar archivos", "Mover a Descargas, Música o Videos"))
        options.append(MenuOption("4", "⚙️  Ajustes", "Usuario, cookies y comprobar el programa"))
        show_header(self.console, HOME)
        return ask_menu(self.console, options, default="1", back_label="🚪 Salir")

    def download_menu(self) -> Optional[str]:
        """Pantalla de descarga.

        Returns:
            ``BACK_KEY`` si el usuario regresó sin hacer nada; None en otro caso.
        """
        self.console.clear()
        show_header(self.console, HOME, "Descargar")
        self.console.print("Copia el enlace del video o canción en tu navegador y pégalo aquí.")
        self.console.print(
            "[dim]Pegar: clic derecho o Ctrl+Shift+V (en el móvil, mantén pulsado). "
            "Para varios enlaces a la vez, escribe la ruta de un archivo .txt con uno por línea.\n"
            "Deja vacío y pulsa Enter para regresar.[/dim]"
        )

        raw_url = Prompt.ask("\n[bold]Enlace[/bold]", default="", show_default=False)
        if not raw_url.strip():
            return BACK_KEY
        if looks_like_batch_file(raw_url):
            self._download_batch(raw_url)
            return
        url = normalize_url(raw_url)

        if not url:
            self.console.print("[yellow]⚠ Eso no parece un enlace. Debe empezar por https://, p. ej. https://youtu.be/...[/yellow]")
            return

        # Detectar plataforma
        platform_info = PlatformDetector.detect(url)

        if platform_info.valid:
            self.console.print(f"[green]✓[/green] {platform_info.message}")

            if platform_info.platform == Platform.YOUTUBE and extract_playlist_id(url):
                if not has_video_reference(url) or ConfirmPrompt.ask(
                    "\nEste enlace pertenece a una lista de reproducción. "
                    "¿Descargar la lista completa? (No = solo este video)",
                    default=False,
                ):
                    self._download_playlist(url)
                    return

            selection = self._ask_quality()
            if selection is None:
                return
            quality, choice, audio_format = selection

            # Realizar descarga
            self.console.print("\n[cyan]Iniciando descarga...[/cyan]")

            download_thumbnail = (choice == 3)

            result = self.downloader.download(
                url=url,
                quality=quality,
                output_path=self.base_path,
                platform=platform_info.name,
                download_thumbnail=download_thumbnail
            )

            if result.success:
                self.console.print("\n[green]✓ Descarga completada exitosamente[/green]")
                self.console.print(f"[dim]Título: {result.title}[/dim]")
                self.console.print(f"[dim]Artista: {result.artist}[/dim]")
                self.console.print(f"[dim]Ubicación: {result.file_path}[/dim]")
                if result.duration:
                    minutes = int(result.duration) // 60
                    seconds = int(result.duration) % 60
                    self.console.print(f"[dim]Duración: {minutes}:{seconds:02d}[/dim]")
                if result.record_id:
                    self.console.print(f"[dim]ID de registro: {result.record_id}[/dim]")

                # Si es audio, procesar metadatos
                if choice == 3 and audio_format and result.file_path:
                    self._process_audio_with_metadata(result, audio_format)

                # Preguntar si desea organizar el archivo (solo en móvil con permisos)
                if self.env_info and self.env_info.is_mobile and self.env_info.has_storage_permission:
                    self._ask_organize_file(result.file_path)
            else:
                self.console.print("\n[red]✗ Error en la descarga[/red]")
                self.console.print(f"[red]{result.error_message}[/red]")

        else:
            supported = ", ".join(PlatformDetector.get_supported_platforms())
            self.console.print(f"[red]✗[/red] {platform_info.message}")
            self.console.print(f"[dim]Plataformas soportadas: {supported}[/dim]")

    def _ask_quality(self) -> Optional[tuple[Quality, int, Optional[AudioFormat]]]:
        """Pregunta calidad (y formato si es audio).

        Returns:
            (calidad, opción elegida, formato de audio) o None si se cancela.
        """
        self.console.print("\n[bold]¿Qué quieres guardar?[/bold]")
        key = ask_menu(self.console, [
            MenuOption("1", "🎬 Video 720p (recomendado)", "Buena calidad y ocupa poco espacio"),
            MenuOption("2", "🎬 Video en máxima calidad", "La mejor imagen posible; el archivo es más grande"),
            MenuOption("3", "🎵 Solo audio", "Para música o podcasts"),
        ])
        if key == BACK_KEY:
            return None

        # Las opciones de audio se identifican con choice == 3 en los flujos de descarga.
        choice = int(key)
        quality = {1: Quality.RECOMMENDED, 2: Quality.MAXIMUM, 3: Quality.AUDIO}[choice]

        # Si es audio, preguntar formato
        audio_format = None
        if choice == 3:
            audio_format = self._select_audio_format()
            if audio_format is None:
                return

        return quality, choice, audio_format

    def _download_playlist(self, url: str) -> None:
        """Flujo de descarga de una playlist de YouTube (video por video)."""
        self.console.print("\n[bold cyan]═══ DESCARGAR PLAYLIST ═══[/bold cyan]\n")
        self.console.print("[dim]Leyendo la lista...[/dim]")

        info = self.playlist_downloader.fetch_info(url)
        if info is None:
            self.console.print("[red]✗ No se pudo obtener la playlist (¿es privada o no existe?)[/red]")
            self.console.print("[dim]Si es privada, configura cookies en: Ajustes > Cookies[/dim]")
            return

        available = len(info.downloadable)
        unavailable = len(info.entries) - available
        self.console.print(f"[bold]{info.title}[/bold]")
        self.console.print(f"[dim]{len(info.entries)} videos: {available} disponibles, {unavailable} no disponibles[/dim]")
        if info.truncated:
            self.console.print(f"[yellow]⚠ La lista es muy grande: solo se procesarán los primeros {MAX_PLAYLIST_ITEMS}[/yellow]")
        if available == 0:
            self.console.print("[yellow]⚠ No hay videos disponibles para descargar[/yellow]")
            return

        selection = self._ask_quality()
        if selection is None:
            return
        quality, choice, audio_format = selection

        output_dir = self.playlist_downloader.output_dir_for(info, self.base_path)
        self.console.print(f"\n[dim]Destino: {output_dir}[/dim]")
        if not ConfirmPrompt.ask(f"¿Descargar {available} videos?", default=True):
            self.console.print("[dim]Operación cancelada[/dim]")
            return

        on_success = None
        if choice == 3 and audio_format:
            def on_success(result) -> None:
                self._process_audio_with_metadata(result, audio_format)

        self.console.print("\n[cyan]Iniciando descarga de la lista (Ctrl+C para detener)...[/cyan]")
        summary = self.playlist_downloader.download_entries(
            info.entries, quality, output_dir,
            download_thumbnail=(choice == 3), on_success=on_success, total=len(info.entries),
        )
        self._show_playlist_summary(summary)

        if summary.failed and not summary.interrupted:
            if ConfirmPrompt.ask(f"\n¿Reintentar los {len(summary.failed)} videos fallidos?", default=False):
                retry = self.playlist_downloader.download_entries(
                    [o.entry for o in summary.failed], quality, output_dir,
                    download_thumbnail=(choice == 3), on_success=on_success, total=len(info.entries),
                )
                self._show_playlist_summary(retry)

    def _download_batch(self, raw_path: str) -> None:
        """Flujo de descarga por lotes desde un archivo .txt (una URL por línea)."""
        self.console.print("\n[bold cyan]═══ DESCARGA POR LOTES ═══[/bold cyan]\n")

        path = normalize_user_path(raw_path)
        if path is None:
            self.console.print("[yellow]⚠ Ruta vacía[/yellow]")
            return
        try:
            batch = parse_batch_file(path)
        except BatchFileError as e:
            self.console.print(f"[red]✗ {e}[/red]")
            return

        self.console.print(
            f"[bold]{path.name}[/bold]: {len(batch.items)} URLs válidas, "
            f"{len(batch.invalid)} rechazadas, {batch.duplicates} duplicadas"
        )
        if batch.invalid:
            table = Table(box=box.SIMPLE)
            table.add_column("Línea", justify="right")
            table.add_column("Contenido")
            table.add_column("Motivo")
            for line in batch.invalid:
                table.add_row(str(line.line_number), line.text[:60], line.reason)
            self.console.print(table)
        if batch.truncated:
            self.console.print(f"[yellow]⚠ Solo se procesarán las primeras {MAX_BATCH_ITEMS} URLs[/yellow]")
        if not batch.items:
            self.console.print("[yellow]⚠ No hay URLs válidas para descargar[/yellow]")
            return

        selection = self._ask_quality()
        if selection is None:
            return
        quality, choice, audio_format = selection

        self.console.print(f"\n[dim]Destino: {self.base_path}[/dim]")
        if not ConfirmPrompt.ask(f"¿Descargar {len(batch.items)} URLs?", default=True):
            self.console.print("[dim]Operación cancelada[/dim]")
            return

        on_success = None
        if choice == 3 and audio_format:
            def on_success(result) -> None:
                self._process_audio_with_metadata(result, audio_format)

        self.console.print("\n[cyan]Iniciando descarga del lote (Ctrl+C para detener)...[/cyan]")
        summary = self.batch_downloader.download_items(
            batch.items, quality, self.base_path,
            download_thumbnail=(choice == 3), on_success=on_success,
        )
        self._show_playlist_summary(summary, heading="RESUMEN DEL LOTE")

        if summary.failed and not summary.interrupted:
            if ConfirmPrompt.ask(f"\n¿Reintentar las {len(summary.failed)} URLs fallidas?", default=False):
                retry = self.batch_downloader.download_items(
                    [o.entry for o in summary.failed], quality, self.base_path,
                    download_thumbnail=(choice == 3), on_success=on_success, total=len(batch.items),
                )
                self._show_playlist_summary(retry, heading="RESUMEN DEL LOTE")

    def _show_playlist_summary(self, summary: PlaylistSummary, heading: str = "RESUMEN DE LA PLAYLIST") -> None:
        """Muestra el resumen final de una descarga de playlist o de lote."""
        self.console.print(f"\n[bold cyan]═══ {heading} ═══[/bold cyan]")
        self.console.print(
            f"[green]✓ Descargados: {len(summary.succeeded)}[/green]  "
            f"[red]✗ Fallidos: {len(summary.failed)}[/red]  "
            f"[yellow]⏭ Omitidos: {len(summary.skipped)}[/yellow]  "
            f"[dim]Sin procesar: {len(summary.aborted)}[/dim]"
        )
        problems = summary.failed + summary.skipped + summary.aborted
        if problems:
            table = Table(box=box.SIMPLE)
            table.add_column("#", justify="right")
            table.add_column("Título")
            table.add_column("Estado")
            table.add_column("Motivo")
            for outcome in sorted(problems, key=lambda o: o.entry.index):
                table.add_row(str(outcome.entry.index), outcome.entry.title[:50], outcome.status, outcome.message[:70])
            self.console.print(table)

    def _ask_organize_file(self, file_path: Path):
        """Preguntar si desea organizar el archivo descargado."""
        if not self.env_info or not self.env_info.is_mobile:
            return

        if not self.env_info.has_storage_permission:
            self.console.print("[yellow]⚠ Organizar archivos requiere permisos de almacenamiento. Ejecuta: termux-setup-storage[/yellow]")
            return

        self.console.print("\n[bold]¿Mover el archivo a otra carpeta del teléfono?[/bold]")
        choice_str = ask_menu(self.console, [
            MenuOption("1", "📁 Descargas", str(self.env_info.downloads_path)),
            MenuOption("2", "🎵 Música", str(self.env_info.music_path)),
            MenuOption("3", "🎬 Videos", str(self.env_info.videos_path)),
        ], default=BACK_KEY, back_label="❌ No mover")

        if choice_str == BACK_KEY:
            return

        dest_map = {
            "1": DestinationFolder.DOWNLOADS,
            "2": DestinationFolder.MUSIC,
            "3": DestinationFolder.VIDEOS
        }

        destination = dest_map[choice_str]

        # La ruta base para organizer es /storage/emulated/0
        storage_base = ANDROID_STORAGE_ROOT

        result = self.file_organizer.move_to_folder(file_path, destination, storage_base)

        if result.success:
            self.console.print("\n[green]✓ Archivo movido exitosamente[/green]")
            self.console.print(f"[dim]Nueva ubicación: {result.destination}[/dim]")
        else:
            self.console.print(f"\n[red]✗ Error al mover archivo: {result.error_message}[/red]")

    def _select_audio_format(self) -> Optional[AudioFormat]:
        """Seleccionar formato de audio."""
        formats = list(AudioFormat)
        recommended = recommended_audio_format(self.env_info.env_type if self.env_info else None)
        system = self.env_info.display_name if self.env_info else "tu equipo"
        self.console.print("\n[bold]¿En qué formato? [dim](Enter elige el recomendado)[/dim][/bold]")
        key = ask_menu(self.console, [
            MenuOption(str(i), fmt.description, f"⭐ Recomendado en {system}" if fmt == recommended else "")
            for i, fmt in enumerate(formats, 1)
        ], default=str(formats.index(recommended) + 1))
        if key == BACK_KEY:
            return None
        return formats[int(key) - 1]

    def _process_audio_with_metadata(self, result, target_format: AudioFormat):
        """Procesar audio: convertir formato e incrustar metadatos."""
        self.console.print("\n[cyan]Procesando audio...[/cyan]")

        current_path = result.file_path
        final_path = current_path

        if current_path.suffix.lower() != f".{target_format.value}":
            self.console.print(f"[dim]Convirtiendo a {target_format.description}...[/dim]")

            conversion_result = self.converter.convert(
                input_path=current_path,
                output_format=target_format
            )

            if conversion_result.success:
                final_path = conversion_result.output_path
                self.console.print("[green]✓[/green] Conversión completada")

                if current_path != final_path and current_path.exists():
                    current_path.unlink()
            else:
                self.console.print(f"[red]✗ Error en conversión: {conversion_result.error_message}[/red]")
                return

        # Incrustar metadatos
        self.console.print("[dim]Incrustando metadatos y carátula...[/dim]")

        title = result.title or "Sin título"
        metadata = AudioMetadata(
            title=title,
            artist=result.artist or "Desconocido",
            album=single_album(title),
            date=result.upload_date,
            cover_path=result.thumbnail_path
        )

        if self.metadata_handler.embed_metadata(final_path, metadata):
            self.console.print("[green]✓[/green] Metadatos incrustados exitosamente")
            self.console.print(f"[dim]Formato final: {final_path.name}[/dim]")

            # Actualizar ruta en el resultado
            result.file_path = final_path

            if result.thumbnail_path and result.thumbnail_path.exists():
                try:
                    result.thumbnail_path.unlink()
                    self.console.print("[dim]✓ Miniatura temporal eliminada[/dim]")
                except Exception as e:
                    self.console.print(f"[yellow]⚠ No se pudo eliminar miniatura: {e}[/yellow]")
        else:
            self.console.print("[yellow]⚠ No se pudieron incrustar metadatos[/yellow]")

    def history_menu(self):
        """Submenú "Mis descargas": consultar, resumir, exportar y limpiar el historial."""
        actions = {
            "1": self._show_recent_downloads,
            "2": self._search_by_name,
            "3": self._search_by_platform,
            "4": self._search_by_date,
            "5": self.recent_summary,
            "6": self.export_history,
            "7": self.cleanup_failed_downloads,
            "8": self.complete_library_covers,
        }
        while True:
            self.console.clear()
            show_header(self.console, HOME, "Mis descargas")
            key = ask_menu(self.console, [
                MenuOption("1", "🕘 Últimas descargas", "Las 20 más recientes"),
                MenuOption("2", "🔎 Buscar por nombre", "Escribe parte del título"),
                MenuOption("3", "🌐 Buscar por plataforma", "YouTube, Facebook, Instagram o TikTok"),
                MenuOption("4", "📅 Buscar por fecha", "Entre dos fechas"),
                MenuOption("5", "📊 Resumen", "Cuántas descargas tienes y de dónde"),
                MenuOption("6", "📤 Exportar historial", "Guardar la lista en un archivo"),
                MenuOption("7", "🧹 Borrar descargas fallidas", "Quita del historial las que dieron error"),
                MenuOption("8", "🖼  Completar portadas", "Carátulas y álbum para tu música ya descargada"),
            ])
            if key == BACK_KEY:
                return
            actions[key]()
            pause(self.console)

    def _show_recent_downloads(self, limit: int = 20):
        """Mostrar descargas recientes."""
        records = self.database.get_recent_downloads(limit)

        if not records:
            self.console.print("[yellow]No hay descargas registradas[/yellow]")
            return

        self._display_downloads_table(records)

    def _search_by_platform(self):
        """Buscar descargas por plataforma."""
        self.console.print("\n[bold]¿De qué plataforma?[/bold]")
        platforms = PlatformDetector.get_supported_platforms()
        key = ask_menu(self.console, [MenuOption(str(i), name) for i, name in enumerate(platforms, 1)])
        if key == BACK_KEY:
            return

        platform = platforms[int(key) - 1]
        records = self.database.search_downloads(platform=platform)

        if not records:
            self.console.print(f"[yellow]No hay descargas de {platform}[/yellow]")
            return

        self._display_downloads_table(records)

    def _search_by_date(self):
        """Buscar descargas por fecha."""
        self.console.print("\n[bold]Búsqueda por fecha[/bold] [dim](formato año-mes-día, p. ej. 2026-03-15; vacío = sin límite)[/dim]")
        date_from = self._ask_valid_date("Desde")
        date_to = self._ask_valid_date("Hasta")

        records = self.database.search_downloads(
            date_from=date_from,
            date_to=date_to
        )

        if not records:
            self.console.print("[yellow]No se encontraron descargas en ese rango de fechas[/yellow]")
            return

        self._display_downloads_table(records)

    def _ask_valid_date(self, prompt: str) -> Optional[str]:
        """Pedir una fecha y validar que tenga formato YYYY-MM-DD."""
        while True:
            value = Prompt.ask(prompt, default="")
            if not value:
                return None
            try:
                datetime.strptime(value, "%Y-%m-%d")
                return value
            except ValueError:
                self.console.print(f"[red]Formato inválido: '{value}'. Usa YYYY-MM-DD (ej. 2024-03-15).[/red]")

    def _search_by_name(self):
        """Buscar descargas por nombre."""
        title = Prompt.ask("\n[bold]Escribe parte del título[/bold] [dim](vacío para regresar)[/dim]", default="", show_default=False)

        if not title:
            return

        records = self.database.search_downloads(title_contains=title)

        if not records:
            self.console.print(f"[yellow]No se encontraron descargas con '{title}'[/yellow]")
            return

        self._display_downloads_table(records)

    def _display_downloads_table(self, records: list):
        """Mostrar tabla de descargas."""
        table = Table(box=box.ROUNDED)
        table.add_column("ID", style="cyan", justify="center")
        table.add_column("Fecha", style="green")
        table.add_column("Plataforma", style="magenta")
        table.add_column("Título", style="white", max_width=40)
        table.add_column("Formato", style="yellow")
        table.add_column("Duración", style="blue", justify="right")

        for record in records:
            duration_str = self._format_duration(record.duration)
            title_short = record.title[:40] + "..." if len(record.title) > 40 else record.title

            table.add_row(
                str(record.id),
                record.date,
                record.platform,
                title_short,
                record.format,
                duration_str
            )

        self.console.print(f"\n[bold]Resultados ({len(records)} descargas):[/bold]\n")
        self.console.print(table)

    def _format_duration(self, seconds: Optional[int]) -> str:
        """Formatear duración."""
        if seconds is None:
            return "N/A"
        seconds = int(seconds)
        minutes = seconds // 60
        secs = seconds % 60
        return f"{minutes}:{secs:02d}"

    def export_history(self):
        """Exportar historial de descargas."""
        show_header(self.console, HOME, "Mis descargas", "Exportar")

        records = self.database.get_recent_downloads(1000)

        if not records:
            self.console.print("[yellow]No hay descargas para exportar[/yellow]")
            return

        self.console.print(f"[dim]Total de descargas: {len(records)}[/dim]\n")

        key = ask_menu(self.console, [
            MenuOption("1", "📄 Texto (TXT)", "Se abre con cualquier editor o el Bloc de notas"),
            MenuOption("2", "📝 Markdown (MD)", "Texto con títulos y listas"),
            MenuOption("3", "🧩 JSON", "Para usar los datos en otros programas"),
        ])
        if key == BACK_KEY:
            return
        choice = int(key)

        # Crear directorio de exportación
        export_dir = self.base_path / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        if choice == 1:
            output_path = export_dir / f"historial_{timestamp}.txt"
            success = self.exporter.export_to_txt(records, output_path)
        elif choice == 2:
            output_path = export_dir / f"historial_{timestamp}.md"
            success = self.exporter.export_to_markdown(records, output_path)
        elif choice == 3:
            output_path = export_dir / f"historial_{timestamp}.json"
            success = self.exporter.export_to_json(records, output_path)

        if success:
            self.console.print("\n[green]✓ Historial exportado exitosamente[/green]")
            self.console.print(f"[dim]Ubicación: {output_path}[/dim]")
        else:
            self.console.print("\n[red]✗ Error al exportar el historial[/red]")

    def organize_files_menu(self):
        """Menú de organización de archivos (solo móvil)."""
        if not self.env_info or not self.env_info.is_mobile:
            self.console.print("[yellow]Esta opción solo está disponible en dispositivos móviles[/yellow]")
            return

        if not self.env_info.has_storage_permission:
            self.console.print("[yellow]⚠ Organizar archivos requiere permisos de almacenamiento. Ejecuta: termux-setup-storage[/yellow]")
            pause(self.console)
            return

        actions = {
            "1": self._list_downloaded_files,
            "2": self._auto_organize_files,
            "3": self._move_specific_file,
        }
        while True:
            self.console.clear()
            show_header(self.console, HOME, "Organizar archivos")
            key = ask_menu(self.console, [
                MenuOption("1", "📄 Ver archivos descargados", f"Los {MAX_LISTED_FILES} más recientes"),
                MenuOption("2", "✨ Ordenar todo automáticamente", "Música a Música y videos a Videos"),
                MenuOption("3", "📦 Mover un archivo", "Eliges el archivo y la carpeta"),
            ])
            if key == BACK_KEY:
                return
            actions[key]()
            pause(self.console)

    def _list_downloaded_files(self):
        """Listar archivos descargados."""
        files = self.file_organizer.list_downloaded_files(self.base_path)

        if not files:
            self.console.print("[yellow]No hay archivos descargados[/yellow]")
            return

        self.console.print(f"\n[bold]Archivos descargados ({len(files)}):[/bold]\n")

        table = Table(box=box.ROUNDED)
        table.add_column("#", style="cyan", justify="center")
        table.add_column("Nombre", style="white", max_width=50)
        table.add_column("Tamaño", style="green", justify="right")
        table.add_column("Fecha", style="yellow")

        for i, file_path in enumerate(files[:MAX_LISTED_FILES], 1):
            size_mb = file_path.stat().st_size / (1024 * 1024)
            date = datetime.fromtimestamp(file_path.stat().st_mtime).strftime('%Y-%m-%d')
            name = file_path.name[:50] + "..." if len(file_path.name) > 50 else file_path.name

            table.add_row(
                str(i),
                name,
                f"{size_mb:.2f} MB",
                date
            )

        self.console.print(table)

    def _auto_organize_files(self):
        """Organizar archivos automáticamente."""
        if not ConfirmPrompt.ask("\n¿Organizar todos los archivos automáticamente?", default=False):
            return

        self.console.print("\n[cyan]Organizando archivos...[/cyan]")

        storage_base = ANDROID_STORAGE_ROOT
        results = self.file_organizer.auto_organize(self.base_path, storage_base)

        success_count = sum(1 for r in results if r.success)
        error_count = len(results) - success_count

        self.console.print(f"\n[green]✓ {success_count} archivos organizados[/green]")
        if error_count > 0:
            self.console.print(f"[red]✗ {error_count} errores[/red]")

    def _move_specific_file(self):
        """Mover archivo específico."""
        files = self.file_organizer.list_downloaded_files(self.base_path)

        if not files:
            self.console.print("[yellow]No hay archivos para mover[/yellow]")
            return

        self.console.print("\n[bold]¿Qué archivo quieres mover?[/bold]")
        shown = files[:MAX_LISTED_FILES]
        key = ask_menu(self.console, [MenuOption(str(i), f.name) for i, f in enumerate(shown, 1)])
        if key == BACK_KEY:
            return

        file_path = shown[int(key) - 1]
        self._ask_organize_file(file_path)

    def recent_summary(self):
        """Mostrar resumen reciente."""
        show_header(self.console, HOME, "Mis descargas", "Resumen")

        total = self.database.get_total_downloads()
        by_platform = self.database.get_downloads_by_platform()
        recent = self.database.get_recent_downloads(5)

        self.console.print(f"[bold]Total de descargas:[/bold] {total}\n")

        if by_platform:
            self.console.print("[bold]Descargas por plataforma:[/bold]")
            table = Table(box=box.SIMPLE)
            table.add_column("Plataforma", style="cyan")
            table.add_column("Cantidad", style="green", justify="right")

            for platform, count in by_platform.items():
                table.add_row(platform, str(count))

            self.console.print(table)
            self.console.print()

        if recent:
            self.console.print("[bold]Últimas 5 descargas:[/bold]")
            self._display_downloads_table(recent)
        else:
            self.console.print("[yellow]No hay descargas recientes[/yellow]")

    def change_user(self):
        """Cambiar usuario."""
        show_header(self.console, HOME, "Ajustes", "Cambiar usuario")
        new_username = normalize_username(Prompt.ask("\n[bold]Nuevo nombre de usuario[/bold]", default=self.username))
        if new_username:
            self.username = new_username
            self.console.print(f"[green]✓[/green] Usuario cambiado a: [bold]{self.username}[/bold]")
        else:
            self.console.print("[yellow]⚠ Nombre no válido (máx. 32 caracteres, sin / \\ ni saltos de línea)[/yellow]")

    def complete_library_covers(self):
        """Buscar e incrustar carátulas en los audios de una carpeta."""
        show_header(self.console, HOME, "Mis descargas", "Completar portadas")
        folder = normalize_user_path(Prompt.ask("\n[bold]Carpeta con tu música[/bold]", default=str(self.base_path)))
        if not folder or not folder.is_dir():
            self.console.print("[yellow]⚠ Esa carpeta no existe[/yellow]")
            return

        files = list_audio_files(folder)
        if not files:
            self.console.print("[yellow]No hay archivos de audio en esa carpeta[/yellow]")
            return

        minutes = max(1, round(len(files) * SECONDS_BETWEEN_SEARCHES / 60))
        self.console.print(
            f"\n{len(files)} archivos. Se modificarán sus etiquetas y se enviará el artista y el título "
            f"de cada canción a Apple (iTunes). Tarda hasta unos {minutes} min; Ctrl+C detiene."
        )
        if not ConfirmPrompt.ask("¿Continuar?", default=False):
            return
        replace = ConfirmPrompt.ask("¿Reemplazar también las portadas que ya existen?", default=False)

        summary = complete_covers(files, self.console, replace=replace)

        if summary.stopped:
            self.console.print(f"\n[yellow]⚠ Detenido: {summary.stopped}[/yellow]")
        self.console.print(f"\n[green]✓[/green] {summary.covers} portadas añadidas · {summary.albums} álbumes corregidos")
        for label, names in (("Sin portada encontrada", summary.not_found), ("Con error", summary.failed)):
            if names:
                self.console.print(f"\n[yellow]{label} ({len(names)}):[/yellow]")
                self.console.print("\n".join(names[:MAX_LISTED_FILES]), markup=False)
                if len(names) > MAX_LISTED_FILES:
                    self.console.print(f"… y {len(names) - MAX_LISTED_FILES} más")
        self.console.print("\n[dim]Re-escanea la biblioteca en tu reproductor para ver los cambios.[/dim]")

    def settings_menu(self):
        """Submenú "Ajustes": usuario, cookies y comprobación del programa."""
        actions = {
            "1": self.change_user,
            "2": self._cookies_menu,
            "3": self._show_system_check,
        }
        while True:
            self.console.clear()
            show_header(self.console, HOME, "Ajustes")
            key = ask_menu(self.console, [
                MenuOption("1", "👤 Cambiar usuario", f"Ahora: {self.username}"),
                MenuOption("2", "🍪 Cookies (contenido privado)", "Para videos privados o con restricción de edad"),
                MenuOption("3", "🩺 Comprobar el programa", "FFmpeg, yt-dlp, carpetas y base de datos"),
            ])
            if key == BACK_KEY:
                return
            actions[key]()
            pause(self.console)

    def _show_system_check(self):
        """Muestra entorno, dependencias, cookies y base de datos."""
        show_header(self.console, HOME, "Ajustes", "Comprobar el programa")
        # Información del entorno
        self.console.print("[bold]Entorno:[/bold]")
        EnvironmentDetector.show_info(self.env_info, self.console)
        self.console.print()

        # Dependencias
        self.console.print("[bold]Dependencias:[/bold]")
        DependencyChecker.show_status(self.console)

        try:
            import mutagen
            self.console.print("[green]✓[/green] [bold]mutagen[/bold]")
            self.console.print(f"  [dim]Versión: {mutagen.version_string}[/dim]")
        except ImportError:
            self.console.print("[red]✗[/red] [bold]mutagen[/bold]")
            self.console.print("  [red]No está instalado[/red]")

        # Cookies
        self.console.print()
        self.cookie_manager.show_status()

        # Base de datos
        self.console.print("\n[bold]Base de datos:[/bold]")
        self.console.print(f"  [dim]Ubicación: {self.database.db_path}[/dim]")
        self.console.print(f"  [dim]Total de registros: {self.database.get_total_downloads()}[/dim]")

        # Instrucciones específicas para Termux
        if self.env_info and self.env_info.env_type == EnvironmentType.TERMUX:
            self.console.print("\n[bold cyan]Termux - Comandos útiles:[/bold cyan]")
            self.console.print("  [dim]• Mantener despierto: termux-wake-lock[/dim]")
            self.console.print("  [dim]• Configurar almacenamiento: termux-setup-storage[/dim]")
            self.console.print("  [dim]• Instalar FFmpeg: pkg install ffmpeg[/dim]")
            self.console.print("  [dim]• Instalar Python: pkg install python[/dim]")

    def _cookies_menu(self):
        """Submenú de gestión de cookies para contenido privado."""
        show_header(self.console, HOME, "Ajustes", "Cookies")
        self.console.print("[dim]Las cookies son tu sesión iniciada en la web: permiten descargar contenido privado o restringido.[/dim]")
        self.console.print(f"[dim]Carpeta: {self.cookie_manager.cookies_dir}[/dim]\n")

        self.cookie_manager.show_status()

        has_browsers = self.env_info and not self.env_info.is_mobile and self.env_info.available_browsers
        options = [MenuOption("1", "📂 Cargar archivo de cookies", "Un cookies.txt exportado con una extensión del navegador")]
        if has_browsers:
            options.append(MenuOption("2", "🌐 Tomar cookies del navegador", "Automático: usa tu sesión de Chrome, Firefox, etc."))
        options += [
            MenuOption("3", "🧪 Probar cookies", "Comprueba si siguen funcionando"),
            MenuOption("4", "🗑️  Eliminar cookies de una plataforma"),
            MenuOption("5", "🗑️  Eliminar todas las cookies"),
        ]
        choice = ask_menu(self.console, options, default=BACK_KEY)

        if choice == "1":
            self._configure_cookie_file()
        elif choice == "2":
            self._configure_browser_cookies()
        elif choice == "3":
            self._test_cookies()
        elif choice == "4":
            self._clear_platform_cookies()
        elif choice == "5":
            if ConfirmPrompt.ask("\n¿Eliminar todas las cookies?", default=False):
                self.cookie_manager.clear()

    def _select_platform(self, prompt_text: str = "Selecciona la plataforma") -> Optional[str]:
        """Seleccionar plataforma de la lista."""
        self.console.print(f"\n[bold]{prompt_text}:[/bold]")
        platforms = CookieManager.PLATFORMS
        key = ask_menu(self.console, [
            MenuOption(
                str(i), platform.capitalize(),
                "✓ con cookies" if self.cookie_manager.has_cookies(platform) else "sin cookies",
            )
            for i, platform in enumerate(platforms, 1)
        ])
        if key == BACK_KEY:
            return None
        return platforms[int(key) - 1]

    def _configure_cookie_file(self):
        """Configurar cookies desde archivo cookies.txt para una plataforma."""
        platform = self._select_platform("Cargar cookies para")
        if not platform:
            return

        self.console.print(f"\n[bold]Cargar cookies para [cyan]{platform.capitalize()}[/cyan][/bold]")
        self.console.print("[dim]Exporta tus cookies con una extensión como 'Get cookies.txt LOCALLY'[/dim]")
        self.console.print("[dim]desde tu navegador (Chrome, Firefox, etc.)[/dim]\n")

        dest_path = self.cookie_manager.get_cookie_path(platform)
        self.console.print(f"[dim]Se copiará a: {dest_path}[/dim]")

        if self.env_info and self.env_info.is_mobile:
            default_path = str(self.env_info.home_path / f"{platform}_cookies.txt")
            self.console.print(f"[dim]En Termux, coloca tu archivo en: {default_path}[/dim]")
        else:
            default_path = ""

        file_path = normalize_user_path(Prompt.ask("\nRuta al archivo cookies.txt", default=default_path))

        if not file_path:
            self.console.print("[yellow]⚠ No se proporcionó una ruta[/yellow]")
            return

        self.cookie_manager.configure_file(platform, file_path)

    def _configure_browser_cookies(self):
        """Configurar cookies extrayéndolas del navegador para una plataforma."""
        platform = self._select_platform("Extraer cookies para")
        if not platform:
            return

        if not self.env_info or not self.env_info.available_browsers:
            self.console.print("[yellow]No se detectaron navegadores instalados[/yellow]")
            return

        self.console.print(f"\n[bold]Selecciona el navegador para extraer cookies de [cyan]{platform.capitalize()}[/cyan]:[/bold]")

        browsers = self.env_info.available_browsers
        key = ask_menu(self.console, [
            MenuOption(str(i), name.capitalize()) for i, name in enumerate(browsers, 1)
        ])
        if key == BACK_KEY:
            return

        browser_name = browsers[int(key) - 1]

        try:
            browser_enum = Browser(browser_name)
            self.console.print(f"\n[cyan]Extrayendo cookies de {browser_name} para {platform}...[/cyan]")
            self.cookie_manager.configure_from_browser(platform, browser_enum)
        except ValueError:
            self.console.print(f"[red]Navegador no soportado: {browser_name}[/red]")

    def _test_cookies(self):
        """Probar si las cookies de una plataforma son válidas."""
        platform = self._select_platform("Probar cookies de")
        if not platform:
            return

        if not self.cookie_manager.has_cookies(platform):
            self.console.print(f"\n[yellow]⚠ No hay cookies configuradas para {platform}[/yellow]")
            return

        self.console.print(f"\n[cyan]Probando cookies de {platform}...[/cyan]")

        result = self.cookie_manager.test_cookies(platform)

        if result.valid:
            self.console.print(f"[green]✓ {result.message}[/green]")
        else:
            self.console.print(f"[red]✗ {result.message}[/red]")

    def _clear_platform_cookies(self):
        """Eliminar cookies de una plataforma específica."""
        platform = self._select_platform("Eliminar cookies de")
        if not platform:
            return

        if not self.cookie_manager.has_cookies(platform):
            self.console.print(f"\n[yellow]⚠ No hay cookies configuradas para {platform}[/yellow]")
            return

        if not ConfirmPrompt.ask(f"\n¿Eliminar las cookies de [bold]{platform}[/bold]?", default=False):
            self.console.print("[dim]Operación cancelada[/dim]")
            return

        self.cookie_manager.clear(platform)

    def cleanup_failed_downloads(self):
        """Limpiar descargas fallidas del historial."""
        show_header(self.console, HOME, "Mis descargas", "Borrar descargas fallidas")

        failed = self.database.get_failed_downloads()

        if not failed:
            self.console.print("[green]✓[/green] No hay descargas con errores")
            return

        self.console.print(f"[yellow]Se encontraron [bold]{len(failed)}[/bold] descargas con errores:[/yellow]\n")

        table = Table(box=box.ROUNDED)
        table.add_column("ID", style="cyan", justify="center")
        table.add_column("Fecha", style="green")
        table.add_column("Plataforma", style="magenta")
        table.add_column("Título", style="white", max_width=40)
        table.add_column("Duración", style="yellow", justify="right")
        table.add_column("Estado", style="red")

        for record in failed:
            duration_str = self._format_duration(record.duration)
            title_short = record.title[:40] + "..." if len(record.title) > 40 else record.title
            status = "Error" if record.status == "failed" else "0:00"

            table.add_row(
                str(record.id),
                record.date,
                record.platform,
                title_short,
                duration_str,
                status
            )

        self.console.print(table)

        if ConfirmPrompt.ask(f"\n¿Eliminar [bold]{len(failed)}[/bold] registros con errores?", default=True):
            deleted = self.database.delete_failed_downloads()
            self.console.print(f"\n[green]✓[/green] {deleted} registros eliminados del historial")
        else:
            self.console.print("[yellow]Operación cancelada[/yellow]")

    def run(self):
        """Ejecutar aplicación principal."""
        # Detectar entorno automáticamente
        self.detect_environment()

        # Bucle principal
        pause(self.console)
        while self.running:
            self.console.clear()
            self.show_banner()
            choice = self.show_main_menu()

            if choice == "1":
                if self.download_menu() != BACK_KEY:
                    pause(self.console)
            elif choice == "2":
                self.history_menu()
            elif choice == "3":
                self.organize_files_menu()
            elif choice == "4":
                self.settings_menu()
            elif choice == BACK_KEY and ConfirmPrompt.ask("\n¿Seguro que quieres salir?", default=True):
                self.console.print("\n[green]¡Hasta luego![/green]\n")
                self.running = False


def _configure_logging() -> None:
    """Configura logging: silencioso por defecto; UMD_DEBUG=1 lo envía a stderr."""
    level = logging.DEBUG if os.environ.get("UMD_DEBUG") else logging.CRITICAL
    logging.basicConfig(level=level, format="%(asctime)s %(name)s %(levelname)s %(message)s")


def main() -> None:
    """Punto de entrada principal."""
    _configure_logging()
    try:
        downloader = UniversalDownloader()
        downloader.run()
    except KeyboardInterrupt:
        console.print("\n[yellow]Aplicación interrumpida por el usuario[/yellow]")
        sys.exit(0)
    except Exception as e:  # noqa: BLE001 - frontera de la aplicación
        logging.getLogger(__name__).exception("Error fatal")
        console.print(f"\n[red]Error: {e}[/red]")
        if os.environ.get("UMD_DEBUG"):
            raise
        console.print("[dim]Ejecuta con UMD_DEBUG=1 para ver el detalle técnico[/dim]")
        sys.exit(1)


if __name__ == "__main__":
    main()

"""Stage existing Markdown and API contracts without changing their source files."""
from pathlib import Path
import re
import shutil
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / '.pages-build'
SOURCE = BUILD / 'source'
ACTIVITIES = (
    '01-architecture', '02-api-design', '03-distributed-consistency',
    '04-persistence-concurrency-testing', '05-security-deployment-observability',
    '06-architecture-decisions-operations',
)
CONTRACTS = (
    ('openapi', 'order-api-v1.yaml', 'OpenAPI · API REST', 'Contrato de creación, consulta y errores de órdenes.'),
    ('asyncapi', 'order-processing-v1.yaml', 'AsyncAPI · Eventos', 'Contrato de comandos y eventos de integración.'),
)


def copy(relative):
    source = ROOT / relative
    target = SOURCE / relative
    if not source.is_file():
        raise FileNotFoundError(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def main():
    # Only the dedicated generated source directory is replaced.
    if BUILD.is_symlink() or SOURCE.is_symlink():
        raise RuntimeError('Refusing to overwrite a symbolic link')
    if SOURCE.exists():
        shutil.rmtree(SOURCE)
    SOURCE.mkdir(parents=True)
    (BUILD / '.gitignore').write_text('*\n', encoding='utf-8')
    copy(Path('README.md'))
    for activity in ACTIVITIES:
        folder = ROOT / 'docs' / activity
        if not (folder / 'README.md').is_file():
            raise FileNotFoundError(folder / 'README.md')
        for path in sorted(folder.rglob('*.md')):
            copy(path.relative_to(ROOT))
    for folder, filename, title, description in CONTRACTS:
        relative = Path('contracts') / folder / filename
        copy(relative)
        content = (SOURCE / relative).read_text(encoding='utf-8')
        page = SOURCE / relative.parent / 'index.md'
        page.write_text(
            f'# {title}\n\n{description}\n\n'
            f'[Descargar contrato YAML]({filename}) · [Ver en GitHub]'
            f'(https://github.com/cmartinezs/order-processing-platform/blob/master/{relative.as_posix()})\n\n'
            f'## Contrato completo\n\n```yaml\n{content.rstrip()}\n```\n', encoding='utf-8')
    css = SOURCE / 'assets' / 'portal.css'
    css.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / 'pages-assets' / 'portal.css', css)
    # Catch broken relative links outside fenced code blocks before the strict MkDocs build.
    errors = []
    checks = 0
    pages = sorted(SOURCE.rglob('*.md'))
    for page in pages:
        prose = re.sub(r'(?ms)^\s*```[^\n]*\n.*?^\s*```\s*$', '', page.read_text(encoding='utf-8'))
        for raw in re.findall(r'\]\(([^)\s]+)\)', prose):
            url = urlsplit(raw)
            if url.scheme or url.netloc or not url.path:
                continue
            target = (page.parent / unquote(url.path)).resolve()
            checks += 1
            if not target.is_relative_to(SOURCE.resolve()) or not target.exists():
                errors.append(f'{page.relative_to(SOURCE)} -> {raw}')
    if errors:
        raise SystemExit('Broken relative links:\n' + '\n'.join(errors))
    print(f'Staged {len(pages)} Markdown pages; {checks} relative links verified.')


if __name__ == '__main__':
    main()

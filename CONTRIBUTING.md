# Cómo contribuir

## Ramas

| Rama | Para qué | Quién escribe |
|---|---|---|
| tu rama (`feature/...`) | Trabajo diario | Commits tuyos |
| `main` | Lo que se puede publicar | Solo por PR |

Lo que se publica en el servidor es siempre un **tag** (`v1.2.0`), que no se mueve nunca: si una
versión falla, se vuelve a publicar el tag anterior.

## Mensajes de commit

La versión se calcula sola a partir de los mensajes de commit, con
[Conventional Commits](https://www.conventionalcommits.org/es/v1.0.0/):

```
tipo: descripción en español, en minúscula y sin punto final
```

| Tipo | Cuándo | Efecto en la versión |
|---|---|---|
| `feat` | Funcionalidad nueva o cambio visible para el usuario del juzgado | Sube MENOR (1.0.0 → 1.1.0) |
| `fix` | Corrección de un error, o ajuste de un texto o estilo | Sube PARCHE (1.0.0 → 1.0.1) |
| `perf`, `revert` | Rendimiento; deshacer un commit | Sube PARCHE |
| `docs`, `test`, `refactor`, `style`, `build`, `ci`, `chore` | Documentación, pruebas, orden interno, formato, dependencias, CI, mantenimiento | No sube la versión ni sale en el CHANGELOG |

Ejemplos: `feat(cartas): plantilla del 3er JPL`, `fix: la agenda no mostraba los cupos del sábado`.
Un cambio que obliga a tocar el servidor (variable nueva obligatoria, migración que no se puede
deshacer) lleva `!` y una línea `BREAKING CHANGE: qué hacer al publicar` en el cuerpo: sube MAYOR.

La CI revisa el formato en cada PR. Si un commit no lo cumple: `git rebase -i` (opción `reword`).

## Cómo sale una versión

1. Se mergea un PR a `main`.
2. La acción **Versión** (`.github/workflows/version.yml`) abre o actualiza el PR
   `chore: versión X.Y.Z`, con el número nuevo en `config/version.py` y la sección del
   `CHANGELOG.md`, ya escritos. Se puede dejar abierto mientras entran más cambios.
3. Al mergearlo se crean el tag `vX.Y.Z` y su release en GitHub.
4. Se publica ese tag en el servidor (DESPLIEGUE.md). La versión se ve al pie de cada página.

No edites a mano `config/version.py`, `version.txt`, `CHANGELOG.md` ni `.release-please-manifest.json`:
`procesos/tests/test_version.py` falla si quedan desalineados.

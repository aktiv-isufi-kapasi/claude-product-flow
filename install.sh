#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Skill folders to link into. Claude Code always; other agents that read
# SKILL.md skills only when they are installed (their home folder exists).
# Cursor also loads ~/.claude/skills, so it needs no folder of its own.
TARGETS=("$HOME/.claude/skills")
[ -d "$HOME/.codex" ] && TARGETS+=("$HOME/.codex/skills")

# Remove links to skills that no longer exist in this repo (renamed or deleted),
# including the old single-file commands in ~/.claude/commands/
links=("$HOME/.claude/commands/"*.md)
for dir in "${TARGETS[@]}"; do links+=("$dir/"*); done
for link in "${links[@]}"; do
    [ -L "$link" ] || continue
    target=$(readlink "$link")
    if [[ "$target" == "$SCRIPT_DIR/"* && ! -e "$target" ]]; then
        rm "$link"
        name=$(basename "$link")
        echo "Removed: ${name%.md} from $(dirname "$link")"
    fi
done

for dir in "${TARGETS[@]}"; do
    mkdir -p "$dir"
    for skill in "$SCRIPT_DIR/skills/"*/; do
        [ -f "$skill/SKILL.md" ] || continue
        name=$(basename "$skill")
        target="$dir/$name"
        if [ -e "$target" ] && [ ! -L "$target" ]; then
            echo "Skipped: $name (a skill with this name already exists in $dir and is not managed by this repo)"
            continue
        fi
        ln -sfn "${skill%/}" "$target"
    done
    echo "Installed $(ls -d "$SCRIPT_DIR/skills/"*/ | wc -l) skills into $dir"
done

# Install post-merge hook so git pull auto-installs new skills
HOOK_DIR="$SCRIPT_DIR/.git/hooks"
HOOK_FILE="$HOOK_DIR/post-merge"

mkdir -p "$HOOK_DIR"
cat > "$HOOK_FILE" << 'EOF'
#!/bin/bash
"$(git rev-parse --show-toplevel)/install.sh"
EOF
chmod +x "$HOOK_FILE"

echo ""
echo "Done. Restart your agent (Claude Code, Codex, Cursor) to see new skills."
echo "Future 'git pull' will auto-install new skills."

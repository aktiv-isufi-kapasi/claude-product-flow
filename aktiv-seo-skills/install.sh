#!/bin/bash
set -e

SKILLS_DIR="$HOME/.claude/skills"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$SKILLS_DIR"

# Remove links to skills that no longer exist in this repo (renamed or deleted)
for link in "$SKILLS_DIR/"*; do
    [ -L "$link" ] || continue
    target=$(readlink "$link")
    if [[ "$target" == "$SCRIPT_DIR/"* && ! -e "$target" ]]; then
        rm "$link"
        echo "Removed: /$(basename "$link")"
    fi
done

skipped=0
for skill in "$SCRIPT_DIR/skills/"*/; do
    [ -f "$skill/SKILL.md" ] || continue
    name=$(basename "$skill")
    target="$SKILLS_DIR/$name"
    if [ -e "$target" ] && [ ! -L "$target" ]; then
        echo "Skipped: /$name (a folder with this name already exists in $SKILLS_DIR and is not managed by this repo)"
        skipped=1
        continue
    fi
    ln -sfn "${skill%/}" "$target"
    echo "Installed: /$name"
done

if [ "$skipped" = 1 ]; then
    echo ""
    echo "Some skills were skipped because a copied folder of the same name is in $SKILLS_DIR."
    echo "Every aktiv-seo-* skill needs aktiv-seo-core in the same folder, so keep them all from one source:"
    echo "move the copied aktiv-seo-* folders out of $SKILLS_DIR, then run ./install.sh again."
fi

# Copies of these skills under their earlier names (odoo-seo-*) would list every skill twice
legacy=""
for old in "$SKILLS_DIR/"odoo-seo-*; do
    [ -e "$old" ] || continue
    legacy="$legacy $(basename "$old")"
done
if [ -n "$legacy" ]; then
    echo ""
    echo "Earlier names of these skills are still in $SKILLS_DIR:$legacy"
    echo "Claude Code will list both. Move them out (e.g. to ~/odoo-seo-old/) unless you still need them."
fi

# Install a post-merge hook so git pull re-runs the install (git clones only)
if [ -d "$SCRIPT_DIR/.git" ]; then
    HOOK_DIR="$SCRIPT_DIR/.git/hooks"
    HOOK_FILE="$HOOK_DIR/post-merge"
    mkdir -p "$HOOK_DIR"
    cat > "$HOOK_FILE" << 'EOF'
#!/bin/bash
"$(git rev-parse --show-toplevel)/install.sh"
EOF
    chmod +x "$HOOK_FILE"
    echo ""
    echo "Future 'git pull' will re-run the install."
fi

echo ""
echo "Done. Restart Claude Code to activate the skills."

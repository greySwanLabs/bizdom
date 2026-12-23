# Build the static full-text search index after Jekyll writes the site.
# Pagefind is pinned in package.json, so Cloudflare and local builds use the same version.
Jekyll::Hooks.register :site, :post_write do |site|
  npx = Gem.win_platform? ? "npx.cmd" : "npx"
  command = [npx, "--no-install", "pagefind", "--site", site.dest, "--force-language", "en"]
  success = system(*command)
  raise "Pagefind indexing failed; the search index was not deployed." unless success
end

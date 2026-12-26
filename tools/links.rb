# In-text links for TheBizdom. Apply only rows explicitly marked Yes.
require "csv"; require "yaml"
TERMS = YAML.load_file("_data/link_terms.yml")
SUBSTACKS = /\Ahttps:\/\/(thegreyswan|thecuriosity)\.substack\.com\/p\/[a-z0-9-]+\z/
SITE = "https://www.thebizdom.in"
def file_for(slug) = Dir["_posts/**/*"].find { |f| File.file?(f) && File.read(f, encoding: "utf-8")[/^permalink:\s*\/?#{Regexp.escape(slug)}\/?\s*$/] } || Dir["_posts/**/*-#{slug}.{md,markdown,html}"].first
def split_post(file) = File.read(file, encoding: "utf-8").match(/\A(---\s*\n.*?\n---\s*\n)(.*)\z/m).captures
def mask(text)
  cut = text.index(/^\#{2,3}\s*Further reading|<h2 id="further-reading/i)
  t = cut ? text[0...cut] + "\0" * (text.length - cut) : text.dup
  [/\{%.*?%\}/m, /<a\b.*?<\/a>/m, /!?\[[^\]]*\]\([^)]*\)/, /<h[1-6].*?<\/h[1-6]>/m, /^\#{1,6} .*$/, /<[^>]+>/m].each { |r| t = t.gsub(r) { |m| "\0" * m.length } }
  t
end
def spot(masked, phrase, from = 0) = masked.index(/(?<![\p{L}\p{N}_.-])#{Regexp.escape(phrase)}(?![\p{L}\p{N}_-])/, from)
def linked?(text, url)
  t = text.split(/^\#{2,3}\s*Further reading|<h2 id="further-reading/i).first.to_s
  t.include?(url) || (url.start_with?(SITE) && t.include?("(#{url.delete_prefix(SITE)})"))
end
case ARGV[0]
when "suggest", "into"
  slug = ARGV[1].to_s; own = "#{SITE}/#{slug}/"
  files = ARGV[0] == "suggest" ? [file_for(slug)] : Dir["_posts/**/*"].select { |f| File.file?(f) } - [file_for(slug)]
  abort "Story not found: #{slug}" if files.compact.empty?
  files.each do |f|
    _, text = split_post(f); m = mask(text)
    TERMS.sort_by { |k, _| -k.length }.each do |phrase, url|
      next if (ARGV[0] == "into") != (url == own) || linked?(text, url)
      at = spot(m, phrase) or next
      puts "#{File.basename(f)} | #{phrase} | #{url} | …#{text[[at - 60, 0].max, 60 + phrase.length + 60].gsub(/\s+/, ' ')}…"
    end
  end
when "apply"
  done = 0; by_hand = []
  CSV.foreach(ARGV[1], headers: true, encoding: "bom|utf-8") do |r|
    next unless r["Approve"].to_s.strip.casecmp?("yes")
    slug = r["Story URL"].split("/").last; f = file_for(slug); url = r["Link to"]
    (by_hand << [slug, r["Phrase"], "story file not found"]; next) unless f
    head, text = split_post(f)
    next if linked?(text, url)
    m = mask(text); start = text.index(r["Sentence"].to_s[0, 40]) || 0
    at = spot(m, r["Phrase"], start) || spot(m, r["Phrase"])
    (by_hand << [slug, r["Phrase"], "phrase not found"]; next) unless at
    link = f.end_with?(".html") ? %(<a href="#{url}">#{r["Phrase"]}</a>) : "[#{r["Phrase"]}](#{url})"
    text[at, r["Phrase"].length] = link
    File.write(f, head + text); done += 1
  end
  puts "Added #{done} links."; by_hand.each { |x| puts "Do by hand: #{x.join(' | ')}" }
when "check"
  bad = []; warn = []; known = TERMS.values.grep(SUBSTACKS)
  Dir["_site/**/index.html"].each do |f|
    body = File.read(f, encoding: "utf-8")[/<div class="bd-body.*?(?=<div class="bd-col" data-pagefind-ignore>)/m] or next
    me = f.delete_prefix("_site").delete_suffix("index.html"); seen = []
    body.scan(/<a\b[^>]*href="([^"#]+)/).flatten.each do |u|
      path = u.start_with?(SITE) ? u.delete_prefix(SITE) : u
      if path.start_with?("/") && path !~ /\.\w+\z/
        bad << "#{me}: broken link #{u}" unless File.exist?("_site#{path.sub(/[?].*/, '').chomp('/')}/index.html")
        bad << "#{me}: links to itself" if path == me
        warn << "#{me}: links twice to #{path}" if seen.include?(path); seen << path
      elsif u.include?("substack.com") && !known.include?(u)
        bad << "#{me}: Substack address not in link_terms.yml: #{u}"
      end
    end
  end
  puts warn.map { |x| "Warning, #{x}" }, bad; abort "#{bad.size} link problems" if bad.any?; puts "Links are fine."
else abort "Use suggest, into, apply or check."
end

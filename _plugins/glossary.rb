# Marks the first use of each glossary word in a story, in paragraphs only.
# Runs on the finished page, so story files, feeds and search text do not change.
module Bizdom
  module Glossary
    LIMIT = 4
    SKIP = %w(a button code em i figure figcaption blockquote h1 h2 h3 h4).freeze

    module_function

    def apply(html, entries, slug, baseurl)
      start = html.index('<div class="bd-body')
      finish = start && html.index('<div class="bd-col" data-pagefind-ignore', start)
      return html unless finish

      body = html[start...finish]
      words = entries.reject { |e| e["story"] == slug }.flat_map { |e| e["match"].map { |m| [m, e] } }
      return html if words.empty?

      lookup = words.to_h
      pattern = /(?<![\p{L}\p{N}-])(?:#{lookup.keys.sort_by { |w| -w.length }.map { |w| Regexp.escape(w) }.join("|")})(?![\p{L}\p{N}-])/
      used = []
      open_tags = []
      marked = body.split(/(<[^>]+>)/).map do |part|
        if part.start_with?("<")
          name = part[%r!\A</?([a-z0-9]+)!i, 1].to_s.downcase
          if part.start_with?("</")
            at = open_tags.rindex(name)
            open_tags.delete_at(at) if at
          elsif name == "p" || SKIP.include?(name)
            open_tags << name
          end
          next part
        end
        next part unless open_tags.include?("p") && (open_tags & SKIP).empty?

        part.gsub(pattern) do |word|
          entry = lookup[word]
          next word if used.include?(entry) || used.size >= LIMIT

          used << entry
          %(<button type="button" class="bd-gloss" popovertarget="gloss-#{id(entry)}">#{word}</button>)
        end
      end.join
      return html if used.empty?

      cards = used.map do |entry|
        more = entry["story"] ? %( <a href="#{baseurl}/#{entry["story"]}/">Read the story</a>) : ""
        %(<div class="bd-gloss-card" id="gloss-#{id(entry)}" popover data-pagefind-ignore><b>#{entry["term"]}</b><p>#{entry["meaning"]}#{more}</p></div>)
      end.join
      html[0...start] + marked + cards + html[finish..-1]
    end

    def id(entry)
      Jekyll::Utils.slugify(entry["term"])
    end
  end
end

Jekyll::Hooks.register :posts, :post_render do |post|
  entries = post.site.data["glossary"]
  post.output = Bizdom::Glossary.apply(post.output, entries, post.data["slug"], post.site.config["baseurl"].to_s) if entries
end

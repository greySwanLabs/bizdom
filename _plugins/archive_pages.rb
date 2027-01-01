# Builds /house/<name>/ and /place/<name>/ pages from story labels.
# A label gets a page only when at least MIN stories carry it.
module Bizdom
  class ArchivePages < Jekyll::Generator
    safe true
    priority :low

    MIN = 3
    SKIP = ["All India", "Global"].freeze
    ERAS = ["Before 1757", "Company Raj (1757-1857)", "Crown & Swadeshi (1858-1918)",
            "War & Freedom (1919-1947)", "Licence Raj (1947-1991)",
            "LPG (1991-2010)", "Current (2010-)"].freeze
    KINDS = { "business_houses" => "house", "regions" => "place" }.freeze

    def generate(site)
      posts = site.posts.docs.reject { |post| post.data["is_generated"] }
      urls = {}
      KINDS.each do |field, kind|
        groups = Hash.new { |hash, key| hash[key] = [] }
        posts.each { |post| Array(post.data[field]).uniq.each { |name| groups[name] << post } }
        urls[field] = {}
        groups.sort.each do |name, stories|
          next if stories.size < MIN || SKIP.include?(name)

          label = name.sub(/\AGlobal: /, "")
          url = "/#{kind}/#{slug(label)}/"
          raise "Two #{field} labels share the address #{url}" if urls[field].value?(url)

          urls[field][name] = url
          site.pages << page(site, kind, label, url, stories)
        end
      end
      site.data["archive_urls"] = urls
    end

    private

    def slug(text)
      Jekyll::Utils.slugify(text.delete("'’"), :mode => "latin")
    end

    def page(site, kind, label, url, stories)
      eras = ERAS.map do |era|
        in_era = stories.select { |story| story.data["main_era"] == era }
        { "name" => era, "stories" => in_era.sort_by(&:date).reverse } unless in_era.empty?
      end.compact
      Jekyll::PageWithoutAFile.new(site, site.source, url, "index.html").tap do |page|
        page.data.merge!(
          "layout" => "archive", "kind" => kind, "label" => label,
          "title" => "#{label}: business history stories",
          "description" => "#{stories.size} stories from Indian business history on #{label}, arranged by period.",
          "count" => stories.size, "eras" => eras
        )
      end
    end
  end
end

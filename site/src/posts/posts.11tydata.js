// Defaults for every post in this folder.
// New posts get the same address pattern WordPress used: /YYYY/MM/DD/slug/
export default {
  layout: "post.njk",
  eleventyComputed: {
    permalink: (data) => {
      if (data.permalink) return data.permalink;
      if (data.draft) return false;
      const d = new Date(data.page.date);
      const p = (n) => String(n).padStart(2, "0");
      return `/${d.getFullYear()}/${p(d.getMonth() + 1)}/${p(d.getDate())}/${data.page.fileSlug}/`;
    },
  },
};

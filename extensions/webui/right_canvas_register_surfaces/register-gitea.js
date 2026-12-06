import { store } from "/usr/plugins/gitea_projects/webui/store.js";

export default async function registerGiteaSurface(surfaces) {
  surfaces.registerSurface({
    id: "gitea",
    title: "Gitea",
    image: "/usr/plugins/gitea_projects/webui/brand.svg",
    order: 41,
    modalPath: "/usr/plugins/gitea_projects/webui/repository.html",
    async open(payload = {}) {
      if (payload.project) await store.load(payload.project);
    },
  });
}

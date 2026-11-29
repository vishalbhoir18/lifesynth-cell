// "Biology" tab: every established principle of life and how the simulation implements it.
import { icon } from "./icons.js";

export const PRINCIPLES = [
  {
    title: "Cellular organisation → multicellularity",
    bio: "All organisms are made of cells. Multicellularity often begins when daughter cells fail to separate after division (clonal development), as in experimentally evolved ‘snowflake’ yeast.",
    sim: "Each genome carries a body plan of up to 12 cell genes <code>(parent, hex direction, cell fate)</code>. A zygote divides along it and the daughters stay attached.",
    ref: "Ratcliff et al. 2012 PNAS; Ratcliff et al. 2015 Nat. Commun.; Bozdag et al. 2023 Nature",
  },
  {
    title: "Division of labour",
    bio: "In volvocine algae, colonies split work between specialised cell types (germ–soma). Specialists beat generalists when trade-offs are convex.",
    sim: "Seven cell types. The ancestral protocyte does everything badly (photosynthesis 0.15, motility 0.32, feeding 0.32); a specialist does one job at 1.0.",
    ref: "Kirk 2005 BioEssays; Michod 2007 PNAS",
  },
  {
    title: "Metabolism and Kleiber's law",
    bio: "Metabolic rate scales with body mass to the ¾ power, and with temperature by roughly 2× per 10 °C (Q10).",
    sim: "<code>cost = k · M^0.75 · Q10^((T−20)/10)</code> plus the cost of swimming and signalling. Respiration returns matter to the medium.",
    ref: "Kleiber 1932; West, Brown & Enquist 1997 Science",
  },
  {
    title: "Photosynthesis and nutrient uptake",
    bio: "Autotrophs fix inorganic nutrients with light. Uptake saturates (Michaelis–Menten / Monod), and dense phytoplankton shade each other.",
    sim: "<code>P = rate · light · N/(K+N)</code>, with light attenuated by <code>exp(−k·biomass)</code> (Lambert–Beer) in each patch of water.",
    ref: "Michaelis & Menten 1913; Monod 1949",
  },
  {
    title: "Matter cycles, energy flows",
    bio: "Ecosystems recycle matter (biogeochemical cycles) while energy enters as light and leaves as heat.",
    sim: "The dish is closed. Nutrients, algae, detritus and living biomass always add up to the same total (a test checks it to 10⁻⁸). Decomposers return corpses to the medium.",
    ref: "Lindeman 1942 Ecology",
  },
  {
    title: "Homeostasis",
    bio: "Living systems keep their internal state within limits, and failure is lethal.",
    sim: "Each organism has an energy reserve and tissue health. Starvation and bites damage it; repair costs energy; the brain senses both.",
    ref: "Cannon 1932",
  },
  {
    title: "Growth and development",
    bio: "Organisms grow by cell division and differentiation, following a developmental program.",
    sim: "A cell is added every few ticks when the organism has spare energy beyond its genetic <code>growth_reserve</code>. If a site is taken, development rotates to the next free one (plasticity).",
    ref: "",
  },
  {
    title: "Reproduction and life history",
    bio: "Organisms trade many small offspring against few well-provisioned ones (r/K selection), and sex recombines genomes.",
    sim: "Asexual fission with an evolvable <code>offspring_investment</code>. Compatible mates can recombine: traits cross over, hidden neurons are inherited whole, body plans come intact from one parent.",
    ref: "MacArthur & Wilson 1967",
  },
  {
    title: "Heredity, mutation and evolvability",
    bio: "Genomes are copied with errors. Gene duplication creates raw material for new functions, and mutation rates themselves evolve.",
    sim: "Point mutations, lost synapses, and body-plan duplication or deletion. <code>mutation_rate</code> and <code>mutation_size</code> are genes too.",
    ref: "Ohno 1970; Lenski et al. 2003 Nature",
  },
  {
    title: "Response to stimuli",
    bio: "Microbes perform chemotaxis and phototaxis. Euglena steers with an eyespot, and many organisms recognise kin.",
    sim: "A recurrent neural network per organism reads 27 senses (food direction, light and nutrient gradients, kinship, pain, an internal clock) and drives thrust, turning, biting, mating and secretion.",
    ref: "Berg 2004 ‘E. coli in Motion’; Hamilton 1964",
  },
  {
    title: "Life at low Reynolds number",
    bio: "For microbes viscosity dominates: they stop the moment they stop swimming, and they jitter from Brownian motion.",
    sim: "Overdamped Stokes drag that scales with colony radius (bigger colonies swim faster per flagellum), plus thermal noise (Stokes–Einstein).",
    ref: "Purcell 1977 Am. J. Phys.",
  },
  {
    title: "Food webs and predator–prey cycles",
    bio: "Energy passes up trophic levels inefficiently, and predator and prey populations oscillate.",
    sim: "A diet gene trades plant against meat digestion (assimilation up to 60% for algae, 85% for meat). Hunters bite non-kin, and boom–bust cycles emerge.",
    ref: "Lotka 1925; Volterra 1926; Gause 1934",
  },
  {
    title: "Defence and the size refuge",
    bio: "Predators are gape-limited, so being big is a defence. Predation can select unicells to form colonies.",
    sim: "Bites fade out on prey more than about 2× the predator's mass, and spinocytes wound attackers.",
    ref: "Boraas, Seale & Boxhorn 1998 Evol. Ecol.",
  },
  {
    title: "Ageing",
    bio: "Mortality rises exponentially with age (Gompertz–Makeham). Long life costs somatic maintenance (disposable soma).",
    sim: "Death hazard <code>λ + a·e^(b·age/L)</code> with a genetic lifespan <code>L</code>. Longer-lived genotypes pay higher upkeep.",
    ref: "Gompertz 1825; Kirkwood 1977 Nature",
  },
  {
    title: "Speciation and phylogeny",
    bio: "Lineages diverge until they form distinct species, and the tree of life records their history.",
    sim: "A newborn that drifts past the speciation threshold from its species' founder founds a new species, with a generated binomial name. Mating needs genetic compatibility.",
    ref: "Mayr 1942; Darwin 1859",
  },
  {
    title: "Rhythms, heterogeneity and signals",
    bio: "Life is entrained by day and night, patchy habitats create niches, and cells talk with diffusible chemicals.",
    sim: "Day/night light cycle, drifting bright patches, and pheromones that diffuse and decay (Fick's law).",
    ref: "Bassler & Losick 2006 Cell",
  },
  {
    title: "Central dogma and systems biology (Gene Lab)",
    bio: "Genes are transcribed into mRNA and translated into proteins that catalyse metabolism. Metabolites feed back on gene expression through transcription factors.",
    sim: "A 16-gene virtual cell with ribosome-limited translation (proteome allocation) and feedback-regulated metabolism. Edit its DNA, promoters or binding sites and watch the <code>genome → transcriptome → proteome → metabolome → phenome</code> respond, then release it into the dish.",
    ref: "Scott et al. 2010 Science; Weiße et al. 2015 PNAS; Alon 2007 Nat. Rev. Genet.",
  },
  {
    title: "Self-organisation without genes",
    bio: "Simple local rules can produce moving, persistent, self-maintaining patterns.",
    sim: "The CA Lab runs Conway's Game of Life and Lenia, a continuous automaton whose Orbium glides like a microbe.",
    ref: "Gardner 1970 Sci. Am.; Chan 2019 Complex Systems",
  },
];

export function renderAbout(el, repoUrl) {
  el.innerHTML = `
    <button class="close" data-close="overlay" aria-label="Close">${icon("close")}</button>
    <h2>${icon("book")} The biology behind the simulation</h2>
    <p class="sub">Every rule in the dish maps to an established property of life. Explore, challenge it, and
      <a href="${repoUrl}" target="_blank" rel="noopener" style="color:var(--accent)">contribute on GitHub</a>.
      The full derivations and references are in <code>docs/biology.md</code>.</p>
    <div class="principles">
      ${PRINCIPLES.map((p) => `
        <div class="principle">
          <h4>${p.title}</h4>
          <p>${p.bio}</p>
          <p><b style="color:var(--accent)">In the sim:</b> ${p.sim}</p>
          ${p.ref ? `<p class="ref">${p.ref}</p>` : ""}
        </div>`).join("")}
    </div>`;
}

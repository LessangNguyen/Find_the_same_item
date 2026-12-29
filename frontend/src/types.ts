export interface Product {
  id: number;
  name: string;
  gender: string | null;
  master_category: string | null;
  sub_category: string;
  category: string;
  article_type: string;
  colour: string | null;
  season: string | null;
  year: number | null;
  usage: string | null;
  image_url: string;
  thumb_url: string;
  score?: number;
}

export interface Category {
  name: string;
  count: number;
}

export interface AutoInfo {
  category: string;
  vote_ratio: number;
  votes: { category: string; ratio: number }[];
  neighbors: number;
}

export interface SearchResponse {
  requested_category: string;
  category_used: string;
  auto: AutoInfo | null;
  count: number;
  results: Product[];
  model: string;
  took_ms: number;
  remove_bg?: boolean;
  remove_bg_ms?: number | null;
}

export interface WebProduct {
  title: string;
  thumb_url: string;
  image_url: string;
  source_url: string;
  source: string;
  score: number;
}

export interface WebSearchResponse {
  query_used: string;
  count: number;
  results: WebProduct[];
  model: string;
  took_ms: number;
  remove_bg?: boolean;
  remove_bg_ms?: number | null;
}

export interface Filters {
  colours: string[];
  genders: string[];
}

namespace $ {

	export type $bog_agentalfa_alfa_web_parser_count = { code: string, count: number }

	export type $bog_agentalfa_alfa_web_parser_stats = {
		days: number
		totals: {
			articles: number
			last_24h: number
			prefiltered: number
			header_done: number
			body_done: number
			filtered_out: number
			failed: number
			duplicates: number
		}
		by_status: Record< string, number >
		by_source: { source_id: string, name: string, count: number }[]
		by_day: { day: string, by_status: Record< string, number > }[]
		by_event_type: $bog_agentalfa_alfa_web_parser_count[]
		by_okved_section: $bog_agentalfa_alfa_web_parser_count[]
		by_product: $bog_agentalfa_alfa_web_parser_count[]
		relevance_histogram: { bin: number, count: number }[]
		quality: Record< string, unknown >
	}

	export type $bog_agentalfa_alfa_web_parser_source = {
		id: string
		name: string
		description: string
		homepage: string
		type: string
		trust: number
		enabled: boolean
		poll_interval_min: number
		discovery_method: string | null
		last_polled_at: string | null
		last_ok_at: string | null
		last_error: string | null
		articles_24h: number
		stale: boolean
	}

	export type $bog_agentalfa_alfa_web_parser_article_item = {
		id: number
		source_id: string
		source_name: string
		source_type: string
		url: string
		title: string
		description: string | null
		rubric: string | null
		published_at: string | null
		fetched_at: string | null
		status: string
		event_type: string | null
		business_relevance: number | null
		okved_sections: string[]
		products_affected: string[]
		regions: string[]
		direction: string | null
		summary: string | null
		filter_reason: string | null
		n_facts: number
		n_numbers: number
	}

	export type $bog_agentalfa_alfa_web_parser_articles_page = {
		total: number
		page: number
		page_size: number
		items: $bog_agentalfa_alfa_web_parser_article_item[]
	}

	export type $bog_agentalfa_alfa_web_parser_fact = {
		id?: number
		chunk_id?: number
		chunk_idx?: number
		text: string
		quote: string
		kind?: string
		confidence?: number
		start: number | null
		end: number | null
	}

	export type $bog_agentalfa_alfa_web_parser_header = {
		title?: string
		summary?: string
		event_type?: string | null
		entities?: { name: string, type: string, inn: string | null }[]
		okved_sections?: string[]
		okved_codes?: string[]
		regions?: string[]
		products_affected?: string[]
		trade_countries?: string[]
		macro_factors?: string[]
		company_size_relevance?: string[]
		ownership_relevance?: string[]
		direction?: string | null
		horizon?: string | null
		facts?: { text: string, quote: string }[]
		claims_vs_opinions?: string
		business_relevance?: number
	}

	export type $bog_agentalfa_alfa_web_parser_article_full = $bog_agentalfa_alfa_web_parser_article_item & {
		published_at_source: string | null
		discovery_method: string | null
		extraction_method: string | null
		prefilter_score: number | null
		error: string | null
		duplicate_of: number | null
		meta_json: Record< string, unknown >
		header: $bog_agentalfa_alfa_web_parser_header | null
		text: string | null
		paragraphs: string[]
		chunks: { id: number, idx: number, text: string, n_tokens: number }[]
		facts: $bog_agentalfa_alfa_web_parser_fact[]
		numbers: {
			id: number
			chunk_id: number
			metric: string
			value: number
			unit: string | null
			date: string | null
			period: string | null
			quote: string
		}[]
		header_facts: $bog_agentalfa_alfa_web_parser_fact[]
	}

	export type $bog_agentalfa_alfa_web_parser_llm_usage = {
		daily_budget_rub: number
		spent_today_rub: number
		remaining_today_rub: number
		by_day: { day: string, calls: number, tokens_in: number, tokens_out: number, cost_rub: number }[]
		by_stage: { stage: string, calls: number, tokens_in: number, tokens_out: number, cost_rub: number }[]
		by_model: { model: string, model_role: string, calls: number, cost_rub: number }[]
		recent_errors: { ts: string, stage: string, article_id: number | null, model: string, error: string }[]
	}

	export type $bog_agentalfa_alfa_web_parser_taxonomy_axis = {
		multi?: boolean
		description?: string
		values?: ( { code: string, description?: string } | string )[]
	}

	export type $bog_agentalfa_alfa_web_parser_taxonomy = Record< string, $bog_agentalfa_alfa_web_parser_taxonomy_axis | number | string >

	export type $bog_agentalfa_alfa_web_parser_filter = {
		status?: string
		source?: string
		type?: string
		event_type?: string
		okved?: string
		product?: string
		region?: string
		min_relevance?: number
		q?: string
		from?: string
		to?: string
		sort?: string
		page?: number
		page_size?: number
	}

}

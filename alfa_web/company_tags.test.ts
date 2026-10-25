namespace $ {

	const profile = {
		company_id: 'U_1', profile_version: 1, dataset: 'agent', state: 'ready',
		profile_sentence: 'Компания: оптовая торговля.',
		fixed: [ { code: 'TRADE', facet: 'industry', description: 'торговля', parent: null } ],
		inherited: [ { code: 'RU', facet: 'geography', description: 'Россия', parent: null } ],
		specials: [ { id: 's1', text: 'импорт товар', origin: 'анкета', usage_count: 1, implied: [ { code: 'IMPORTER', facet: 'supply_chain', description: 'импортёр', parent: null, p: 0.98 } ] } ],
		rejected_specials: [ { text: 'за 12 месяцев', reason: 'has_digits', reason_text: 'содержит цифры' } ],
		implied: [ { code: 'IMPORTER', facet: 'supply_chain', description: 'импортёр', parent: null, p: 0.98 } ],
		description_sentences: [ 'Один.' ],
		bridged_from: [ 'INDUSTRY.46' ],
	}

	$mol_test({

		'tags page lists fixed, inherited, special and rejected'( $ ) {
			const blocks = $bog_agentalfa_alfa_web_tags_blocks( profile )
			const titles = blocks.filter( block => block.kind === 'section' ).map( block => ( block as any ).title as string )
			$mol_assert_equal( titles.length, 3 )
			$mol_assert_ok( titles[ 0 ].includes( '(1)' ) )
			$mol_assert_ok( titles[ 1 ].includes( '(1)' ) )
			const text = JSON.stringify( blocks )
			$mol_assert_ok( text.includes( 'содержит цифры' ) )
			$mol_assert_ok( text.includes( 'IMPORTER 0.98' ) )
		},

		'pending state shows a message instead of the page'( $ ) {
			const blocks = $bog_agentalfa_alfa_web_tags_blocks_or_wait( { state: 'pending', message: 'Считаю теги' } )
			$mol_assert_equal( blocks.length, 1 )
			$mol_assert_ok( JSON.stringify( blocks ).includes( 'Считаю теги' ) )
			$mol_assert_equal( $bog_agentalfa_alfa_web_tags_blocks_or_wait( profile ).length, $bog_agentalfa_alfa_web_tags_blocks( profile ).length )
		},

		'company tab renders the page from the api'( $ ) {
			$.$mol_fetch = class extends $.$mol_fetch {
				static override json( input: RequestInfo ) {
					if( String( input ).endsWith( '/api/companies/U_1/tags' ) ) return profile
					return $mol_fail( new Error( 'network in a test: ' + input ) )
				}
			}
			const api = $bog_agentalfa_alfa_web_api.make({ $ })
			const doc = $bog_agentalfa_alfa_web_company_tags.make({ $, api: ()=> api, id: ()=> 'U_1' })
			$mol_assert_equal( doc.blocks().length, $bog_agentalfa_alfa_web_tags_blocks( profile ).length )
		},

	})
}

namespace $.$$ {

	$mol_test( {

		'doc renders blocks, table rows and opened detail'( $ ) {
			const doc = $bog_agentalfa_alfa_web_doc.make( { $ } )
			doc.blocks = () => [
				{ kind: 'h', text: 'Заголовок' },
				{ kind: 'table', head: [ 'a', 'b' ], rows: [
					{ cells: [ [ 'x' ], [ { kind: 'tag', text: 't', tone: 'co' } ] ] },
					{ cells: [ [ 'y' ], [] ], open: true, detail: [ { kind: 'pre', text: 'код' } ] },
				] },
			] as any
			$mol_assert_equal( doc.rows().length, 2 )
			$mol_assert_equal( doc.text( 'b0' ), 'Заголовок' )
			$mol_assert_equal( doc.table_columns( 'b1' ), 'repeat(2, auto)' )
			$mol_assert_equal( doc.table_rows( 'b1' ).length, 4 )
			$mol_assert_equal( doc.tone( 'b1.r0.c1.0' ), 'co' )
			$mol_assert_equal( doc.text( 'b1.r1.c0.0' ), 'y' )
			$mol_assert_equal( doc.text( 'b1.r1.d.0' ), 'код' )
		},

		'doc inputs call setters'( $ ) {
			const doc = $bog_agentalfa_alfa_web_doc.make( { $ } )
			let value = 'a'
			doc.blocks = () => [ { kind: 'p', items: [ { kind: 'string', value, set: ( next: string ) => value = next } ] } ] as any
			doc.value( 'b0.0', 'b' )
			$mol_assert_equal( value, 'b' )
		},

	} )

}

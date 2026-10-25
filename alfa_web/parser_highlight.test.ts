namespace $ {

	const plain = ( text: string, marks: $bog_agentalfa_alfa_web_parser_highlight_mark[] )=> $bog_agentalfa_alfa_web_parser_highlight( text.length, marks )
		.map( segment => [ text.slice( segment.start, segment.end ), segment.kinds.join( '+' ) ] )

	$mol_test({

		'no marks gives one plain segment'() {
			$mol_assert_like( plain( 'abc', [] ), [ [ 'abc', '' ] ] )
		},

		'empty text gives no segments'() {
			$mol_assert_like( plain( '', [ { start: 0, end: 3 } ] ), [] )
		},

		'single mark splits text into three parts'() {
			$mol_assert_like(
				plain( 'abcdefgh', [ { start: 2, end: 5, kind: 'forecast' } ] ),
				[ [ 'ab', '' ], [ 'cde', 'forecast' ], [ 'fgh', '' ] ],
			)
		},

		'mark at edges has no empty segments'() {
			$mol_assert_like(
				plain( 'abcd', [ { start: 0, end: 4, kind: 'fact' } ] ),
				[ [ 'abcd', 'fact' ] ],
			)
		},

		'overlapping marks of different kinds'() {
			$mol_assert_like(
				plain( '0123456789', [
					{ start: 1, end: 6, kind: 'opinion' },
					{ start: 4, end: 9, kind: 'fact' },
				] ),
				[ [ '0', '' ], [ '123', 'opinion' ], [ '45', 'fact+opinion' ], [ '678', 'fact' ], [ '9', '' ] ],
			)
		},

		'nested and duplicate marks'() {
			$mol_assert_like(
				plain( '0123456789', [
					{ start: 0, end: 10, kind: 'forecast' },
					{ start: 3, end: 5, kind: 'fact' },
					{ start: 3, end: 5, kind: 'fact' },
				] ),
				[ [ '012', 'forecast' ], [ '34', 'fact+forecast' ], [ '56789', 'forecast' ] ],
			)
		},

		'adjacent marks stay separate'() {
			$mol_assert_like(
				plain( 'aabb', [ { start: 0, end: 2, kind: 'fact' }, { start: 2, end: 4, kind: 'fact' } ] ),
				[ [ 'aa', 'fact' ], [ 'bb', 'fact' ] ],
			)
		},

		'invalid marks are ignored and out of range clamped'() {
			$mol_assert_like(
				plain( 'abcdef', [
					{ start: null, end: 3 },
					{ start: 4, end: 2 },
					{ start: 3, end: 3 },
					{ start: NaN, end: 5 },
					{ start: 4, end: 100, kind: 'opinion' },
					{ start: -5, end: 1 },
				] ),
				[ [ 'a', 'fact' ], [ 'bcd', '' ], [ 'ef', 'opinion' ] ],
			)
		},

		'hints of covering marks are collected'() {
			const segments = $bog_agentalfa_alfa_web_parser_highlight( 6, [
				{ start: 0, end: 4, hint: 'one' },
				{ start: 2, end: 6, kind: 'opinion', hint: 'two' },
			] )
			$mol_assert_like( segments.map( s => s.hints ), [ [ 'one' ], [ 'one', 'two' ], [ 'two' ] ] )
		},

		'segments cover whole text without gaps'() {
			const segments = $bog_agentalfa_alfa_web_parser_highlight( 50, [
				{ start: 5, end: 20 }, { start: 10, end: 30, kind: 'forecast' }, { start: 25, end: 26, kind: 'opinion' },
			] )
			$mol_assert_equal( segments[ 0 ].start, 0 )
			$mol_assert_equal( segments[ segments.length - 1 ].end, 50 )
			for( let i = 1; i < segments.length; ++i ) $mol_assert_equal( segments[ i ].start, segments[ i - 1 ].end )
		},

	})

}

from scripts.evaluate import metrics, severity_choice, category_choice


def test_shared_ordinal_metrics_and_deterministic_choices():
    assert severity_choice({'1':.1,'2':.4,'3':.4,'4':.1}) == 2
    assert category_choice({'b':.5,'a':.5}) == 'a'
    result = metrics([
        {'category':'a','predicted_category':'a','severity':4,'predicted_severity':1},
        {'category':'b','predicted_category':'a','severity':2,'predicted_severity':3}])
    assert result['category_accuracy'] == .5
    assert result['severity_mae'] == 2
    assert result['severity_underestimates'] == 1
    assert result['confusion']['b']['a'] == 1

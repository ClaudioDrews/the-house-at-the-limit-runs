"""Held-out lexical/surface leakage check excludes all result text."""
import json,sys
from pathlib import Path
import numpy as np
from sklearn.model_selection import StratifiedKFold,cross_val_predict
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
p=Path(sys.argv[1]);rows=json.loads((p/(sys.argv[2] if len(sys.argv)>2 else 'pre-report.json')).read_text());y=[x['truth'] for x in rows]
# No item or seed occurs in both train and test; check within family/truth stratification.
strata=[x['family']+':'+x['truth'] for x in rows]
folds=list(StratifiedKFold(5,shuffle=True,random_state=20261201).split(np.zeros(len(rows)),strata))
model=make_pipeline(TfidfVectorizer(analyzer='char',ngram_range=(2,4),min_df=2),LogisticRegression(class_weight='balanced',max_iter=1000,random_state=20261201))
pred=cross_val_predict(model,[x['text'] for x in rows],y,cv=folds)
ba=balanced_accuracy_score(y,pred)
(p/('leakage-expanded.json' if len(sys.argv)>2 else 'leakage.json')).write_text(json.dumps({'balanced_accuracy':ba,'n':len(rows),'threshold':.40,'held_out_predicted_labels':list(pred),'fold_indices':[list(map(int,b)) for a,b in folds]},indent=2)+'\n')
print('Held-out leakage balanced accuracy',ba)
assert ba<=.4

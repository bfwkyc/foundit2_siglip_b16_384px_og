# 랜드마크 기반 특징 비교 (강아지 특화)

[신승민형 00] [오후 9:01] # Load Model

face_landmark_detector_path = 'D:/node1/node_modules/dogHeadDetector.dat'
face_landmark_predictor_path = 'D:/node1/node_modules/landmarkDetector.dat'
[신승민형 00] [오후 9:01] 여기 이 코드에 있는 모델이고 경로 수정해서 사용하시면 되고
[신승민형 00] [오후 9:01] add_known_face("asset/images/dog1.jpg", "sang" )

test_image_path = 'asset/images/dog.jpg'
test_image = cv2.imread(test_image_path)
 
if test_image is None:
    print('The image does not exist in the path.')
else:
    print('image loading complete.')

name_labeling(test_image)
[신승민형 00] [오후 9:01] 여기서 add_known_face 여기 사진에는 내가 찾고자 하는 강아지 사진을 넣고
[신승민형 00] [오후 9:02] test_image_path 여기에는 내가 비교하고자 하는 사진을 넣으면 됩니다
